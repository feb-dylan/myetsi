# ASR evaluation data

Audio in this folder is **never committed** (see the root `.gitignore`). Only this README
and `manifest.example.csv` are tracked.

## Collecting clips

1. Get **consent** from every speaker. Recordings are used only for evaluation.
   Do not use real student recordings without explicit permission.
2. Record short educational questions (3–15 s). Aim for variety:
   - male and female speakers, different ages and accents
   - slow / normal / fast speech
   - quiet room and some background noise
   - different devices (Android phone, laptop mic, headset)
   - school vocabulary (science, maths, history terms)
3. Any format works: `.webm`, `.ogg`, `.m4a`, `.mp3`, `.wav`. The app's own recordings
   are ideal because they match real use.
4. Copy `manifest.example.csv` to `manifest.csv` and add one row per file:
   - `reference`: exactly what was said, in Myanmar Unicode (not Zawgyi). Spaces are ignored.
   - `speaker`, `gender`, `speed`, `noise`, `device`: used to break down the results.

## Running

From `backend/`:

```
python -m scripts.download_models --all      # also gets the openslr80 variant
python -m scripts.evaluate_asr --engines freococo-myanmar_asr,freococo-myanmar_asr_google_openslr80
```

The report is written to `backend/eval_results/asr_report.md`.
