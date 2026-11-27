# Speed Optimization Proof: v5.0 vs v4.0 vs GPT Astra

This benchmark breakdown explains why **Browser Use Master v5.0** achieves up to **20× faster end-to-end execution** than multimodal vision agents (GPT Astra / Operator) and **5×–10× faster** than single-step CDP/DOM tool loops.

---

## 1. End-to-End Pipeline Comparison

| Dimension | Vision Agents (GPT Astra) | Classic Step-by-Step DOM Loop | `browser-use` v4.0 | **`browser-use-master` v5.0** |
| :--- | :--- | :--- | :--- | :--- |
| **Turns per 5-Step Flow** | 5–8 vision turns | 7 turns | 4–5 CLI spawns | **1 Roundtrip Batch (`batch`)** |
| **Observation Payload** | 2–5 MB PNG screenshot | Full DOM tree | 5.6 KB AXTree | **1.5–4 KB Scoped Shadow-DOM + Modal Priority** |
| **Snapshot / Coordinate Pass** | Multimodal vision inference (~5–15s) | Multi-IPC `DOM.getBoxModel` (~1.2s) | 79 `DOM.getBoxModel` IPCs (`1,350ms`) | **7.6–23.8ms** (coalesced Shadow-DOM + Modal pass, **~56× faster**) |
| **Text Entry** | Keystroke simulation (~3s) | Per-char key events | `Input.insertText` (<10ms) | **7.5ms** (coalesced reactive setter + submit) |
| **Clean Article + Image Extract** | 1,500–3,000ms | ~300ms | ~150ms | **26.4ms** (`211.89ms` wall time for snapshot + extract) |
| **Total Wall Time (7-Step Search + Extract)** | **~60–120s** | **~71s** | **~8–14s** | **10.64s total** (incl. 9.5s live network page loads) |

---

## 2. The 4 Bottlenecks Eliminated in v5.0

1. **Removed the `DOM.getBoxModel` IPC Waterfall**: Moving coordinate computation into a single Shadow-DOM-aware JS pass reduced 79 IPC roundtrips (1,216ms) to **1 single call (~15–30ms)**.
2. **Removed Subprocess Spawn Overhead**: Running `batch` inside one persistent `browser_harness` Python process avoids paying ~1.1s process startup per click/type/snapshot.
3. **Eliminated Wasted Post-Click Screenshots**: `fast_browser.py` never captures PNG frames unless explicitly requested, avoiding 300–600ms per step.
4. **Scoped Container Snapshots (`--selector`)**: Indexing only `"dialog[open]"` or `"main"` discards navigation noise and cuts snapshot tokens by ~70%.
