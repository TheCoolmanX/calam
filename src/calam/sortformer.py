"""Chi parla: Sortformer in streaming (nvidia/diar_streaming_sortformer_4spk-v2) in PyTorch puro, senza NeMo.

Dà gli stessi tratti di `diarize()` di NeMo con le impostazioni predefinite (provato su una riunione di 72 minuti:
tratti identici, sulla scheda video e sul processore). Fino a quattro persone; la memoria della scheda video resta
sotto i 700 MB qualunque sia la durata, perché il file passa a pezzi da 27 secondi con una memoria delle persone.

Derivato da NVIDIA NeMo (https://github.com/NVIDIA/NeMo), Copyright (c) NVIDIA CORPORATION,
Apache License 2.0. File di origine (nemo/collections/asr/):
  models/sortformer_diar_models.py, modules/sortformer_modules.py, modules/conformer_encoder.py,
  parts/submodules/conformer_modules.py, parts/submodules/multi_head_attention.py,
  parts/submodules/subsampling.py, parts/submodules/causal_convs.py,
  modules/transformer/transformer_encoders.py, modules/transformer/transformer_modules.py,
  parts/preprocessing/features.py, parts/utils/vad_utils.py.
Modificato: riscritto in forma funzionale per la sola inferenza (batch 1, streaming sincrono).
I pesi del modello (CC-BY-4.0, NVIDIA) si leggono dal file .nemo così com'è.

Uso:
    s = Sortformer(Path("diar_streaming_sortformer_4spk-v2.nemo"), "cuda")
    tratti = s.chi_parla(audio)      # audio float32, 16 kHz, mono, in [-1, 1]
    s.chiudi()

Copyright (c) NVIDIA CORPORATION. Licensed under the Apache License, Version 2.0 (the "License"); you may not use
this file except in compliance with the License. You may obtain a copy of the License at
http://www.apache.org/licenses/LICENSE-2.0. Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
either express or implied. See the License for the specific language governing permissions and limitations under
the License. Le modifiche fanno parte di Calam (GPL-3.0).
"""
from __future__ import annotations

import math
import tarfile
from pathlib import Path
from typing import Callable

import numpy as np
import torch
import torch.nn.functional as F

# --- costanti del modello (model_config.yaml) ---
CAMPIONI_HOP, N_FFT, PREENFASI, GUARDIA_LOG = 160, 512, 0.97, 2.0 ** -24
FATTORE = 8                      # sottocampionamento: un frame d'uscita ogni 8 frame mel (80 ms)
D_FC, TESTE_FC, KERNEL_CONV = 512, 8, 9
D_TF, TESTE_TF = 192, 8
N_SPK = 4
PE_MAX = 5000                    # pos_emb_max_len
# --- streaming «alta latenza» (30,4 s) e soglie interne di SortformerModules ---
CHUNK, CONTESTO_SX, CONTESTO_DX = 340, 1, 40
FIFO, AGGIORNA_OGNI, CACHE, SILENZIO_PER_SPK = 40, 300, 188, 3
SOGLIA_PUNTEGGIO, SOGLIA_SILENZIO, SPINTA_RECENTI = 0.25, 0.2, 0.05
SPINTA_FORTE, SPINTA_DEBOLE, MIN_POSITIVI = 0.75, 1.5, 0.5
INDICE_MAX = 99999
# --- postprocessing predefinito di diarize() (PostProcessingParams) ---
SOGLIA_INIZIO, SOGLIA_FINE = 0.5, 0.5


class Sortformer:
    def __init__(self, file_nemo: Path, dispositivo: str = "cuda"):
        self.dev = torch.device(dispositivo)
        with tarfile.open(file_nemo) as tar:
            membro = next(m for m in tar.getmembers() if m.name.endswith("model_weights.ckpt"))
            sd = torch.load(tar.extractfile(membro), map_location="cpu", weights_only=True)
        self.w = {k: v.to(self.dev) for k, v in sd.items() if not k.endswith("num_batches_tracked")}
        del sd
        self.n_fc = sum(1 for k in self.w if k.startswith("encoder.layers.") and k.endswith(".norm_out.weight"))
        self.n_tf = sum(1 for k in self.w if k.startswith("transformer_encoder.layers.") and k.endswith(".layer_norm_1.weight"))
        # tabella delle posizioni relative, calcolata come NeMo (su CPU, 2*5000-1 posizioni)
        pos = torch.arange(PE_MAX - 1, -PE_MAX, -1, dtype=torch.float32).unsqueeze(1)
        div = torch.exp(torch.arange(0, D_FC, 2, dtype=torch.float32) * -(math.log(10000.0) / D_FC))
        pe = torch.zeros(pos.size(0), D_FC)
        pe[:, 0::2] = torch.sin(pos * div)
        pe[:, 1::2] = torch.cos(pos * div)
        self.pe = pe.unsqueeze(0).to(self.dev)

    def chiudi(self) -> None:
        self.w, self.pe = {}, None
        if self.dev.type == "cuda":
            torch.cuda.empty_cache()

    def _sul_processore(self) -> None:
        """Se la scheda video non ha memoria (per esempio perché la occupa ancora il trascrittore), si continua sul
        processore: è più lento (circa 1,5 minuti per un'ora di audio) ma arriva in fondo."""
        self.w = {k: v.cpu() for k, v in self.w.items()}
        self.pe = self.pe.cpu()
        self.dev = torch.device("cpu")
        torch.cuda.empty_cache()

    # ------------------------------------------------------------------ mel
    def _mel(self, audio: np.ndarray, a: int, b: int) -> torch.Tensor:
        """Frame mel [a, b) del file intero, identici a FilterbankFeatures (center=True, senza dither
        né normalizzazione). Ritorna (1, b-a, 128)."""
        n = len(audio)
        s0, s1 = a * CAMPIONI_HOP - N_FFT // 2, (b - 1) * CAMPIONI_HOP + N_FFT // 2
        # un campione in più a sinistra per la preenfasi; fuori dal file è zero (pad «constant»)
        x = np.zeros(s1 - s0 + 1, dtype=np.float32)
        i0, i1 = max(s0 - 1, 0), min(s1, n)
        x[i0 - (s0 - 1):i1 - (s0 - 1)] = audio[i0:i1]
        x = torch.from_numpy(x).to(self.dev).unsqueeze(0)
        y = x[:, 1:] - PREENFASI * x[:, :-1]  # col campione prima a zero, il primo del file resta com'è
        if s1 > n:                            # il padding a destra è zero anche dopo la preenfasi
            y[:, max(n - s0, 0):] = 0.0
        spec = torch.stft(y, n_fft=N_FFT, hop_length=CAMPIONI_HOP, win_length=self.w["preprocessor.featurizer.window"].numel(),
                          center=False, window=self.w["preprocessor.featurizer.window"], return_complex=True)
        spec = torch.sqrt(torch.view_as_real(spec).pow(2).sum(-1)).pow(2.0)
        mel = torch.log(torch.matmul(self.w["preprocessor.featurizer.fb"], spec) + GUARDIA_LOG)
        return mel.transpose(1, 2)

    # ------------------------------------------------------------ encoder
    def _pre_encode(self, x: torch.Tensor) -> torch.Tensor:
        """ConvSubsampling dw_striding x8: (1, T, 128) -> (1, T/8, 512)."""
        w, p = self.w, "encoder.pre_encode."
        x = F.relu(F.conv2d(x.unsqueeze(1), w[p + "conv.0.weight"], w[p + "conv.0.bias"], stride=2, padding=1))
        for i in (2, 5):
            x = F.conv2d(x, w[p + f"conv.{i}.weight"], w[p + f"conv.{i}.bias"], stride=2, padding=1, groups=x.size(1))
            x = F.relu(F.conv2d(x, w[p + f"conv.{i + 1}.weight"], w[p + f"conv.{i + 1}.bias"]))
        b, c, t, f = x.size()
        return F.linear(x.transpose(1, 2).reshape(b, t, -1), w[p + "out.weight"], w[p + "out.bias"])

    def _lin(self, x, p, bias=True):
        return F.linear(x, self.w[p + ".weight"], self.w[p + ".bias"] if bias else None)

    def _ln(self, x, p):
        return F.layer_norm(x, (x.size(-1),), self.w[p + ".weight"], self.w[p + ".bias"], 1e-5)

    def _attn_relpos(self, x, pos_emb, p):
        """RelPositionMultiHeadAttention (Transformer-XL), senza maschere: con batch 1 sono tutte vuote."""
        b, t, _ = x.shape
        dk = D_FC // TESTE_FC
        q = self._lin(x, p + "linear_q").view(b, -1, TESTE_FC, dk)            # (b, t, h, dk)
        k = self._lin(x, p + "linear_k").view(b, -1, TESTE_FC, dk).transpose(1, 2)
        v = self._lin(x, p + "linear_v").view(b, -1, TESTE_FC, dk).transpose(1, 2)
        pp = self._lin(pos_emb, p + "linear_pos", bias=False).view(1, -1, TESTE_FC, dk).transpose(1, 2)
        q_u = (q + self.w[p + "pos_bias_u"]).transpose(1, 2)
        q_v = (q + self.w[p + "pos_bias_v"]).transpose(1, 2)
        bd = torch.matmul(q_v, pp.transpose(-2, -1))
        # rel_shift
        bh, hh, qlen, plen = bd.size()
        bd = F.pad(bd, (1, 0)).view(bh, hh, -1, qlen)[:, :, 1:].view(bh, hh, qlen, plen)
        ac = torch.matmul(q_u, k.transpose(-2, -1))
        scores = (ac + bd[:, :, :, :ac.size(-1)]) / math.sqrt(dk)
        out = torch.matmul(torch.softmax(scores, dim=-1), v).transpose(1, 2).reshape(b, -1, D_FC)
        return self._lin(out, p + "linear_out")

    def _conv_module(self, x, p):
        w = self.w
        x = F.conv1d(x.transpose(1, 2), w[p + "pointwise_conv1.weight"], w[p + "pointwise_conv1.bias"])
        x = F.glu(x, dim=1)
        pad = (KERNEL_CONV - 1) // 2
        x = F.conv1d(F.pad(x, (pad, pad)), w[p + "depthwise_conv.weight"], w[p + "depthwise_conv.bias"], groups=x.size(1))
        x = F.batch_norm(x, w[p + "batch_norm.running_mean"], w[p + "batch_norm.running_var"],
                         w[p + "batch_norm.weight"], w[p + "batch_norm.bias"], False, 0.1, 1e-5)
        x = F.conv1d(F.silu(x), w[p + "pointwise_conv2.weight"], w[p + "pointwise_conv2.bias"])
        return x.transpose(1, 2)

    def _ff(self, x, p):
        return self._lin(F.silu(self._lin(x, p + "linear1")), p + "linear2")

    def _fastconformer(self, x: torch.Tensor) -> torch.Tensor:
        """ConformerEncoder con bypass_pre_encode, poi encoder_proj: (1, T, 512) -> (1, T, 192)."""
        t = x.size(1)
        x = x * math.sqrt(D_FC)                                    # xscaling
        centro = self.pe.size(1) // 2 + 1
        pos_emb = self.pe[:, centro - t:centro + t - 1]
        for i in range(self.n_fc):
            p = f"encoder.layers.{i}."
            res = x
            res = res + self._ff(self._ln(res, p + "norm_feed_forward1"), p + "feed_forward1.") * 0.5
            res = res + self._attn_relpos(self._ln(res, p + "norm_self_att"), pos_emb, p + "self_attn.")
            res = res + self._conv_module(self._ln(res, p + "norm_conv"), p + "conv.")
            res = res + self._ff(self._ln(res, p + "norm_feed_forward2"), p + "feed_forward2.") * 0.5
            x = self._ln(res, p + "norm_out")
        return self._lin(x, "sortformer_modules.encoder_proj")

    def _transformer(self, x: torch.Tensor) -> torch.Tensor:
        """TransformerEncoder post-LN (18 strati, d 192), poi la testa sigmoide: -> (1, T, 4)."""
        b, t, _ = x.shape
        dh = D_TF // TESTE_TF
        scala = math.sqrt(math.sqrt(dh))
        for i in range(self.n_tf):
            p = f"transformer_encoder.layers.{i}."
            q = self._lin(x, p + "first_sub_layer.query_net").view(b, t, TESTE_TF, dh).permute(0, 2, 1, 3) / scala
            k = self._lin(x, p + "first_sub_layer.key_net").view(b, t, TESTE_TF, dh).permute(0, 2, 1, 3) / scala
            v = self._lin(x, p + "first_sub_layer.value_net").view(b, t, TESTE_TF, dh).permute(0, 2, 1, 3)
            ctx = torch.matmul(torch.softmax(torch.matmul(q, k.transpose(-1, -2)), dim=-1), v)
            ctx = ctx.permute(0, 2, 1, 3).contiguous().view(b, t, D_TF)
            a = self._lin(ctx, p + "first_sub_layer.out_projection")
            a += x
            a = self._ln(a, p + "layer_norm_1")
            o = self._lin(torch.relu(self._lin(a, p + "second_sub_layer.dense_in")), p + "second_sub_layer.dense_out")
            o += a
            x = self._ln(o, p + "layer_norm_2")
        h = self._lin(F.relu(x), "sortformer_modules.first_hidden_to_hidden")
        return torch.sigmoid(self._lin(F.relu(h), "sortformer_modules.single_hidden_to_spks"))

    # ------------------------------------------------- cache degli speaker
    @staticmethod
    def _profilo_silenzio(media, n, emb, preds):
        silenzio = preds.sum(dim=2) < SOGLIA_SILENZIO
        conta = silenzio.sum(dim=1)
        if not (conta > 0).any():
            return media, n
        somma = torch.sum(emb * silenzio.unsqueeze(-1), dim=1)
        nuovo_n = n + conta
        return (media * n.unsqueeze(1) + somma) / torch.clamp(nuovo_n.unsqueeze(1), min=1), nuovo_n

    @staticmethod
    def _spinta(scores, quanti: int, scala: float):
        _, idx = torch.topk(scores, quanti, dim=1, largest=True, sorted=False)
        b_idx = torch.arange(scores.size(0), device=scores.device).view(-1, 1, 1)
        s_idx = torch.arange(scores.size(2), device=scores.device).view(1, 1, -1)
        scores[b_idx, idx, s_idx] -= scala * math.log(0.5)
        return scores

    def _comprimi(self, emb, preds, media_sil):
        """_compress_spkcache: tiene i CACHE frame più utili, ordinati per speaker (inferenza, senza permutazioni)."""
        b, n_frame, n_spk = preds.shape
        per_spk = CACHE // n_spk - SILENZIO_PER_SPK
        # punteggi log: alti per parlato sicuro e non sovrapposto
        lp = torch.log(torch.clamp(preds, min=SOGLIA_PUNTEGGIO))
        l1p = torch.log(torch.clamp(1.0 - preds, min=SOGLIA_PUNTEGGIO))
        scores = lp - l1p + l1p.sum(dim=2).unsqueeze(-1).expand(-1, -1, n_spk) - math.log(0.5)
        # niente parlato -> -inf; niente positivi (sovrapposti) -> -inf se lo speaker ne ha abbastanza
        parla = preds > 0.5
        meno_inf = torch.tensor(float("-inf"), device=scores.device)
        scores = torch.where(parla, scores, meno_inf)
        pos = scores > 0
        togli = (~pos) * parla * (pos.sum(dim=1).unsqueeze(1) >= math.floor(per_spk * MIN_POSITIVI))
        scores = torch.where(togli, meno_inf, scores)
        scores[:, CACHE:, :] += SPINTA_RECENTI
        scores = self._spinta(scores, math.floor(per_spk * SPINTA_FORTE), 2)
        scores = self._spinta(scores, math.floor(per_spk * SPINTA_DEBOLE), 1)
        scores = torch.cat([scores, torch.full((b, SILENZIO_PER_SPK, n_spk), float("inf"), device=scores.device)], dim=1)
        # _get_topk_indices
        n_tot = scores.size(1)
        val, idx = torch.topk(scores.permute(0, 2, 1).reshape(b, -1), CACHE, dim=1, sorted=False)
        idx = torch.where(val != float("-inf"), idx, torch.tensor(INDICE_MAX, device=idx.device))
        idx, _ = torch.sort(idx, dim=1)
        spento = idx == INDICE_MAX
        idx = torch.remainder(idx, n_tot)
        spento += idx >= n_tot - SILENZIO_PER_SPK
        idx[spento] = 0
        # _gather_spkcache_and_preds
        nuova = torch.gather(emb, 1, idx.unsqueeze(-1).expand(-1, -1, emb.size(2)))
        nuova = torch.where(spento.unsqueeze(-1), media_sil.unsqueeze(1).expand(-1, CACHE, -1), nuova)
        nuove_p = torch.gather(preds, 1, idx.unsqueeze(-1).expand(-1, -1, n_spk))
        nuove_p = torch.where(spento.unsqueeze(-1), torch.tensor(0.0, device=preds.device), nuove_p)
        return nuova, nuove_p

    # -------------------------------------------------------- streaming
    @torch.inference_mode()
    def probabilita(self, audio: np.ndarray, avanzamento: Callable[[int, int], None] | None = None) -> np.ndarray:
        """Probabilità per speaker, un frame ogni 80 ms: array (frame, 4). Come forward_streaming di NeMo."""
        audio = np.ascontiguousarray(audio, dtype=np.float32).reshape(-1)
        n_mel = len(audio) // CAMPIONI_HOP
        if n_mel == 0:
            return np.zeros((0, N_SPK), dtype=np.float32)
        passo = CHUNK * FATTORE
        n_chunk = math.ceil(n_mel / passo)
        dev = self.dev
        cache = torch.zeros((1, 0, D_FC), device=dev)
        fifo = torch.zeros((1, 0, D_FC), device=dev)
        cache_p = None
        media_sil = torch.zeros((1, D_FC), device=dev)
        n_sil = torch.zeros((1,), dtype=torch.long, device=dev)
        uscite = []
        inizio, fine, i = 0, 0, 0
        while fine < n_mel:
            sx = min(CONTESTO_SX * FATTORE, inizio)
            fine = min(inizio + passo, n_mel)
            dx = min(CONTESTO_DX * FATTORE, n_mel - fine)
            chunk = self._pre_encode(self._mel(audio, inizio - sx, fine + dx))
            lc, rc = round(sx / FATTORE), math.ceil(dx / FATTORE)
            # cache + FIFO + chunk passano insieme dal FastConformer e dal Transformer
            preds = self._transformer(self._fastconformer(torch.cat([cache, fifo, chunk], dim=1)))
            # streaming_update (sincrono)
            n_c, n_f = cache.size(1), fifo.size(1)
            lung = chunk.size(1) - lc - rc
            fifo_p = preds[:, n_c:n_c + n_f]
            chunk_p = preds[:, n_c + n_f + lc:n_c + n_f + lc + lung]
            fifo = torch.cat([fifo, chunk[:, lc:lc + lung]], dim=1)
            fifo_p = torch.cat([fifo_p, chunk_p], dim=1)
            if n_f + lung > FIFO:
                fuori = min(max(AGGIORNA_OGNI, lung - FIFO + n_f), n_f + lung)
                emb_fuori, p_fuori = fifo[:, :fuori], fifo_p[:, :fuori]
                media_sil, n_sil = self._profilo_silenzio(media_sil, n_sil, emb_fuori, p_fuori)
                fifo = fifo[:, fuori:]
                cache = torch.cat([cache, emb_fuori], dim=1)
                if cache_p is not None:
                    cache_p = torch.cat([cache_p, p_fuori], dim=1)
                if cache.size(1) > CACHE:
                    if cache_p is None:
                        cache_p = torch.cat([preds[:, :n_c], p_fuori], dim=1)
                    cache, cache_p = self._comprimi(cache, cache_p, media_sil)
            uscite.append(chunk_p[0].float().cpu())
            inizio = fine
            i += 1
            if avanzamento is not None:
                avanzamento(i, n_chunk)
        return torch.cat(uscite).numpy()

    def chi_parla(self, audio: np.ndarray, avanzamento: Callable[[int, int], None] | None = None) -> list[tuple[float, float, int]]:
        """Tratti (inizio_s, fine_s, speaker 0-3) come diarize() di NeMo con il postprocessing predefinito
        (onset=offset=0,5, nessun padding né filtro), ordinati per inizio."""
        # TF32 cambia molto i risultati (la memoria delle persone amplifica le piccole differenze): qui resta spento
        tf32 = torch.backends.cuda.matmul.allow_tf32, torch.backends.cudnn.allow_tf32
        torch.backends.cuda.matmul.allow_tf32 = torch.backends.cudnn.allow_tf32 = False
        try:
            try:
                return tratti_da_probabilita(self.probabilita(audio, avanzamento))
            except torch.cuda.OutOfMemoryError:
                if self.dev.type != "cuda":
                    raise
                self._sul_processore()
                return tratti_da_probabilita(self.probabilita(audio, avanzamento))
        finally:
            torch.backends.cuda.matmul.allow_tf32, torch.backends.cudnn.allow_tf32 = tf32


def tratti_da_probabilita(probs: np.ndarray) -> list[tuple[float, float, int]]:
    """ts_vad_post_processing + binarization di NeMo: ogni frame da 80 ms vale 8 frame da 10 ms."""
    tratti = []
    n = probs.shape[0] * FATTORE
    secondi = lambda j: round(float(np.float32(j * 0.01)), 2)  # NeMo passa da un tensore float32
    for spk in range(probs.shape[1]):
        parla, inizio = False, 0
        for f, p in enumerate(probs[:, spk]):
            if parla and p < SOGLIA_FINE:
                if f * FATTORE > inizio:
                    tratti.append((secondi(inizio), secondi(f * FATTORE), spk))
                parla = False
            elif not parla and p > SOGLIA_INIZIO:
                inizio, parla = f * FATTORE, True
        if parla and n - 1 > inizio:                # ultimo tratto: NeMo chiude all'ultimo frame da 10 ms
            tratti.append((secondi(inizio), secondi(n - 1), spk))
    return sorted(tratti)
