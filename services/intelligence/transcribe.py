"""One local audio note per process. Read only bounded in-memory media."""

import io
import json
import os
import sys


def extract(raw: bytes, model_dir: str):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["OMP_NUM_THREADS"] = "2"
    import av
    import numpy as np
    from faster_whisper import WhisperModel

    samples = []
    n = 0
    flags = []
    with av.open(
        io.BytesIO(raw),
        mode="r",
        options={
            "protocol_whitelist": "pipe",
            "format_whitelist": "wav,ogg,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2",
        },
    ) as reader:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in reader.decode(audio=0):
            frame.pts = None
            for part in resampler.resample(frame):
                samples.append(part.to_ndarray().reshape(-1))
                n += part.samples
            if n >= 16000 * 60:
                flags.append("Only the first minute was analysed")
                break
    if not samples or max(np.max(np.abs(a.astype(np.int32))) for a in samples) < 100:
        return {"flags": flags + ["No audible speech detected"]}
    waveform = np.concatenate(samples)[: 16000 * 60].astype(np.float32) / 32768
    model = WhisperModel(
        model_dir,
        device="cpu",
        compute_type="int8",
        cpu_threads=2,
        local_files_only=True,
    )
    segments, info = model.transcribe(
        waveform,
        beam_size=2,
        condition_on_previous_text=False,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 600},
    )
    text = " ".join(seg.text.strip() for seg in segments).strip()
    if not text:
        return {"flags": flags + ["No speech detected, check the original"]}
    if info.language != "en":
        flags.append(
            "High error risk in Hindi and Marathi. Listen to the original and record a correction."
        )
    return {
        "flags": flags + ["Verify the transcript against the original"],
        "language": info.language,
        "transcript": text[:2400],
    }


if __name__ == "__main__":
    print(
        json.dumps(
            extract(sys.stdin.buffer.read(5 * 1024 * 1024 + 1), sys.argv[1]),
            ensure_ascii=True,
        )
    )
