# AI video with HyperFrames

[HyperFrames](https://github.com/heygen-com/hyperframes) turns HTML into video. It runs per project through `npx`, so nothing is installed globally. Choose the **AI video** profile in `make setup`.

## What setup does

- Installs FFmpeg, yt-dlp, whisper.cpp, espeak-ng, uv and mise; mise provides Node.js (HyperFrames needs 22.19 or later) and Python.
- Creates a Kokoro voiceover environment in `~/.venvs/kokoro` (Python 3.13, `kokoro-onnx`, `soundfile`). Zsh points `HYPERFRAMES_PYTHON` at it. Kokoro downloads its voice model on first use.
- Downloads the Parakeet transcription model (about 650 MB, no Python needed).
- Runs `npx hyperframes skills update` when Claude Code or Codex is installed, which installs the HyperFrames skills for your agents.
- Sets `HYPERFRAMES_NO_TELEMETRY=1` for its own calls only. To opt out everywhere, run `npx hyperframes telemetry disable` or export `HYPERFRAMES_NO_TELEMETRY=1`.

Setup is safe to rerun and skips what is already there. Rendering downloads its own headless Chrome the first time.

Not automated, because they need your account: voiceover through HeyGen (`npx hyperframes auth login`) or ElevenLabs (`ELEVENLABS_API_KEY`). On a work Mac, downloading third-party videos with yt-dlp may need your employer's approval.

## Make a video

```sh
npx hyperframes init my-video
cd my-video
npx hyperframes preview
npx hyperframes render --output output.mp4
```

`preview` opens the editor in your browser. Options such as `--fps 60 --quality high` and other formats (`--format webm`) are listed in the [CLI reference](https://hyperframes.heygen.com/packages/cli).

## Voiceover and transcripts

```sh
npx hyperframes tts "Welcome to HyperFrames" --voice af_heart --output narration.wav
npx hyperframes tts --list
npx hyperframes transcribe narration.wav --model small.en
npx hyperframes transcribe video.mp4 --model small --language es
```

Voices that start with `ef_` and similar non-English prefixes need espeak-ng, which setup installs. Whisper models download on first `transcribe`. A `.en` model translates other languages to English, so leave off `.en` for other languages. `npx hyperframes models install parakeet` is what setup runs for the Parakeet model.

## Check it works

```sh
npx hyperframes doctor
```

## Claude Code and Codex

Setup installs the skills, so open the agent in your project folder and ask. In Claude Code the entry skill is `/hyperframes:hyperframes`. To use the plugin instead of plain skills:

```sh
claude plugin marketplace add heygen-com/hyperframes
claude plugin install hyperframes@hyperframes
codex plugin marketplace add heygen-com/hyperframes
codex plugin add hyperframes@hyperframes
```

Refresh the skills later with `npx hyperframes skills update`.

## Claude app or ChatGPT

These have no local skills and cannot run commands on your Mac. Ask for a HyperFrames composition (HTML), paste it into the project made by `init`, then preview and render as above. Give the chat context: attach or link the [HyperFrames documentation](https://hyperframes.heygen.com) or the skill files from the repository, and say what video size and length you want.

## Sample prompts

With Claude Code or Codex (skills installed):

1. "Using the HyperFrames skill (`/hyperframes:hyperframes` in Claude Code), make a 30-second product explainer for https://example.com with a Kokoro voiceover and captions. Preview it, then render output.mp4."
2. "Transcribe screen-recording.mp4 with Parakeet, then make a captioned 45-second short with the best moments. Keep the original audio."
3. "Make a vertical 1080x1920 social clip with three title cards, a bold headline style and background music from music.mp3."
4. "Animate this CSV as a bar chart race, 20 seconds, with a title and a one-line takeaway at the end."
5. "Run `npx hyperframes doctor` and fix anything that stops rendering."

With the Claude app or ChatGPT:

6. "Write a HyperFrames composition (HTML) for a 20-second landscape intro for my podcast. Include the title, a waveform-style animation and captions from this script: ... Tell me which files to create."
7. "Here is my product launch announcement: ... Turn it into a 30-second HyperFrames video plan: scene list with timings, on-screen text, and a voiceover script I can give to `npx hyperframes tts`. Then write the composition HTML."
