# KaushalKatha 3.0 — adaptive artisan interview

A warm, mobile-first Flask prototype for preserving traditional craft knowledge.

## What changed in 2.1
- The artisan interview is deterministic and does not wait for an AI model.
- Pottery, weaving, carpentry, metalworking and general-skill question sequences are built in.
- A draft is saved as soon as the artisan starts the interview.
- Each answer is saved to SQLite immediately before moving to the next question.
- The artisan can skip a question without losing previous answers.
- Review and approval remain under artisan control.
- Learner answers search only approved guides and interview notes. If no approved record matches, the app says the information is not documented.
- Ollama is an optional enhancement, never a dependency for the core workflow.
- Wispr Flow remains usable by dictating into the focused transcript/answer fields. Native recording separately preserves audio.

## What changed in 3.0
- Base questions remain specific to pottery, weaving, carpentry, metalworking and other traditional skills.
- Relevant deterministic follow-ups are selected from the artisan's latest answer, with topic tracking to avoid asking the same follow-up twice.
- Every response is written to SQLite as it is dictated or typed, before the next question appears. Corrections update the existing answer; repeated submissions do not create duplicate notes.
- Ollama remains optional and is used only for an explicitly requested guide enhancement. There are no paid API calls or model requirements.
- The interface uses a restrained, warm palette, system sans-serif typography, clearer spacing, keyboard focus states and a compact mobile navigation bar.
- Wispr Flow focused-field support is built into transcript, interview-answer and learner-question fields.

## Windows PowerShell setup
Extract the ZIP. Open the folder containing `app.py` and `requirements.txt` in VS Code.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

Open http://127.0.0.1:5000

If PowerShell blocks activation:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Run without Ollama
Nothing else is required. The interview, saving, review, library and source-grounded learner search work without a model or API key.

## Optional Ollama enhancement
If Ollama is installed and its local server is running, set these in `.env`:
```env
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:4b
OLLAMA_TIMEOUT=45
```
In the review panel, click **Try local AI enhancement (optional)**. The interview never calls Ollama. This optional review action has a 48-second browser timeout; if Ollama does not respond, your saved answers remain available for manual review. No remote or paid API is used.

## Wispr Flow dictation
Use the **Focus for Wispr Flow** button beside the transcript, interview answer, or learner question. Then activate Wispr Flow with the shortcut configured in the Flow app and speak. Flow inserts the dictation into the focused field; interview answers autosave as text arrives and show a saved status. Corrections replace the saved text for that question. Review the text before continuing. The transcript is still saved when you start the interview.

This is a focused-field integration with Wispr Flow's desktop dictation workflow. KaushalKatha does not launch Flow, receive its microphone stream, or use an undocumented endpoint. Wispr's official [developer page](https://wisprflow.ai/developers) describes dictation across apps and websites, while its official [MCP connector](https://docs.wisprflow.ai/articles/9551372685-connect-an-mcp-client-to-wispr-flow-remote-mcp-server) is for read-only meeting notes and transcripts, not dictation. Wispr Flow remains a separate app and service. Use KaushalKatha's Record button to preserve the original microphone audio locally with the session. Browser speech recognition remains available as a separate fallback.

## Important prototype limitations
This is a local development prototype, not a production deployment. Before collecting real artisan data at scale, add authentication, role-based access, secure media storage, database backups, consent withdrawal/deletion, audit trails, CSRF/rate limiting and community permissions. Obtain informed consent before recording or publishing traditional knowledge.

## Run the checks
From the project folder, install the requirements as above, then run:
```powershell
python -m unittest discover -s tests -v
```
