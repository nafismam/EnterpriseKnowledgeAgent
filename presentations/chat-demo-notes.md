# Polimi assistant demo

## Website presentation sequence

Start Ollama, run `python website.py` from the repository folder, and open
[the local chatbot](http://127.0.0.1:8765). Click **New chat**. The following
sequence was tested in the browser against the local PDFs and Qwen3 8B.

| Type this | Expected behaviour |
|---|---|
| How many credits do I need to graduate, and how many of those are for the thesis? | The assistant asks which programme you mean. |
| CS | The assistant resumes the question and returns 120 ECTS total, including 20 for thesis preparation and the final exam. It cites Computer Science PDF pages 9 and 46. |
| For T2A, state both minimum credit requirements for TABA and TABA plus TABB. | At least 45 CFU from TABA and at least 55 CFU across TABA and TABB combined, citing page 40. |
| List the courses in TABA. | 19 distinct course codes and titles, citing pages 19 and 20. This turn uses the course tables directly. |

Rehearse the same wording and programme replies once on the presentation
computer. The two fresh Qwen replies took about 113 and 71 seconds on the
cloud CPU. Repeating the successful requests locally can reuse the saved
answers. The course listing was effectively instant.

## Show the programme follow-up

Open the notebook in Jupyter or VS Code with Ollama running. Run the cells above **Ask the Polimi assistant**, then run the chat cell.

1. Ask **How many credits do I need to graduate?**
2. The assistant asks you to choose a programme.
3. Reply **Architecture**. The assistant remembers the original question, searches the Architecture PDF, and answers **120 CFU**, citing page 7.

Explain that Python handles the follow-up and limits the search to the chosen programme. Qwen3 8B writes the answer from the retrieved evidence.

## Show a direct question and an evidence limit

- **How many credits is Machine Learning in T2I, and when is it taught?** The assistant answers **5 CFU, second semester**, citing page 12.
- **What was my personal score on the Electrical Engineering admission assessment?** The assistant says it could not find enough evidence in the loaded regulations.

## What we verified

The notebook chat passed **10/10 checks** using cached Qwen replies where available. The checks covered blank input, missing programme, unclear reply, Architecture follow-up, direct T2I lookup, Italian TABA limits, Electrical degree requirements, a personal record, an unsupported year, and the **New question** reset.

Earlier fresh Ollama runs verified the Architecture follow-up and direct Machine Learning answer. Those Ollama calls took about **49 seconds** and **90 seconds** on the cloud CPU, respectively. Have the notebook and Ollama ready before the demo. GitHub renders a static preview of the notebook.
