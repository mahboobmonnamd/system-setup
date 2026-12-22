# AI video with HyperFrames

[HyperFrames](https://github.com/heygen-com/hyperframes) turns HTML into video. Projects run it through `npx`. Choose the **AI video** profile in `make setup`.

## What setup does

- Installs FFmpeg, yt-dlp, whisper.cpp, espeak-ng, uv and mise; mise provides Node.js (HyperFrames needs 22.19 or later) and Python.
- Creates a Kokoro voiceover environment in `~/.venvs/kokoro` (uv-managed Python 3.13, `kokoro-onnx` and `soundfile` from PyPI), rebuilding it if it is broken. Kokoro downloads its voice model on first use. `HYPERFRAMES_PYTHON` must point at it: the curated Zsh sets that. If your Zsh link was skipped, add `export HYPERFRAMES_PYTHON="$HOME/.venvs/kokoro/bin/python"` to your own shell file.
- Downloads the Parakeet transcription model (about 650 MB) into the HyperFrames cache. It is rerun every time and finishes a partial download.
- Installs the HyperFrames agent skills globally (`~/.claude/skills`, `~/.agents/skills` and the global skill folders of other installed agents) only when they are missing and `~/.claude` or `~/.codex` exists. On a fresh Mac, open Claude Code (or Codex) once, then run `npx hyperframes skills update`. Setup never refreshes skills you already have; set `HYPERFRAMES_SKIP_SKILLS=1` to keep it from touching them at all.
- Runs the pinned HyperFrames version set in `scripts/media_setup.sh` (`HYPERFRAMES_VERSION`) on Node 24 through mise, without changing your default Node. The commands below use the latest version.
- Sets `HYPERFRAMES_NO_TELEMETRY=1` and `DO_NOT_TRACK=1` for its own calls only. To opt out everywhere, run `npx hyperframes telemetry disable` or export `HYPERFRAMES_NO_TELEMETRY=1`.
- If this step fails, setup still finishes and exits non-zero; rerun `bash scripts/media_setup.sh video voice`.

Setup is safe to rerun and skips what is already there. Rendering downloads its own headless Chrome the first time.

Not automated, because they need your account: voiceover through HeyGen (`npx hyperframes auth login`) or ElevenLabs (`ELEVENLABS_API_KEY`). On a work Mac, the AI video tools need your employer's approval (`WORK_APPROVED=1`), and downloading third-party videos with yt-dlp may too.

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
npx hyperframes transcribe narration.wav
npx hyperframes transcribe narration.wav --engine whisper --model small.en
npx hyperframes transcribe video.mp4 --engine whisper --model small --language es
```

Voices that start with `ef_` and similar non-English prefixes need espeak-ng, which setup installs. Once Parakeet is installed the default engine uses it and ignores `--model`; add `--engine whisper` to choose a Whisper model, which downloads on first use. A `.en` model translates other languages to English, so leave off `.en` for other languages. `npx hyperframes models install parakeet` is what setup runs for the Parakeet model.

## Check it works

```sh
npx hyperframes doctor
```

## Claude Code and Codex

If skills are installed (see above), open the agent in your project folder and ask. In Claude Code the entry skill is `/hyperframes`. To use the plugin instead of plain skills (its skills are then named `/hyperframes:hyperframes`):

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

1. "Using the HyperFrames skill (`/hyperframes`), make a 30-second product explainer for https://example.com with a Kokoro voiceover and captions. Preview it, then render output.mp4."
2. "Transcribe screen-recording.mp4 with Parakeet, then make a captioned 45-second short with the best moments. Keep the original audio."
3. "Make a vertical 1080x1920 social clip with three title cards, a bold headline style and background music from music.mp3."
4. "Animate this CSV as a bar chart race, 20 seconds, with a title and a one-line takeaway at the end."
5. "Run `npx hyperframes doctor` and fix anything that stops rendering."

With the Claude app or ChatGPT:

6. "Write a HyperFrames composition (HTML) for a 20-second landscape intro for my podcast. Include the title, a waveform-style animation and captions from this script: ... Tell me which files to create."
7. "Here is my product launch announcement: ... Turn it into a 30-second HyperFrames video plan: scene list with timings, on-screen text, and a voiceover script I can give to `npx hyperframes tts`. Then write the composition HTML."
