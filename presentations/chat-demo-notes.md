# Polimi assistant demo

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
