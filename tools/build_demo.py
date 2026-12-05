"""Builds the demo video from the recorded frames and, when present, the voiceover clips.

  python3 tools/build_demo.py [OUT=work/demo]

Reads OUT/frames.txt and OUT/timing.json (written by tools/record_demo.js) and OUT/voice_fit/<scene>.wav.
Writes OUT/argus_demo.mp4 (H.264, 30 fps, 1920x1080, AAC). Each clip starts 0.2 s after its scene.
"""
import json, os, subprocess, sys
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "work/demo")
T = json.load(open(os.path.join(OUT, "timing.json")))
clips = [(s, os.path.join(OUT, "voice_fit", s["id"] + ".wav")) for s in T["scenes"]]
clips = [(s, p) for s, p in clips if os.path.exists(p)]
cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(OUT, "frames.txt")]
for _, p in clips: cmd += ["-i", p]
vf = "fps=30,scale=1920:1080:flags=lanczos,format=yuv420p"
if clips:
    parts = "".join(f"[{i + 1}:a]adelay={int((s['start'] + 0.2) * 1000)}:all=1[a{i}];" for i, (s, _) in enumerate(clips))
    mix = "".join(f"[a{i}]" for i in range(len(clips))) + f"amix=inputs={len(clips)}:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad[a]"
    cmd += ["-filter_complex", f"[0:v]{vf}[v];{parts}{mix}", "-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
else:
    cmd += ["-vf", vf]
cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-t", f"{T['total']:.2f}", "-movflags", "+faststart", os.path.join(OUT, "argus_demo.mp4")]
subprocess.run(cmd, check=True, cwd=OUT)
d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "csv=p=0", os.path.join(OUT, "argus_demo.mp4")], capture_output=True, text=True).stdout.strip()
print("argus_demo.mp4:", d, "(seconds, bytes); voice clips:", len(clips))
