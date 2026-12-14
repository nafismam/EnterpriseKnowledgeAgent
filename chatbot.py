"""Run the Polimi regulations chatbot in a terminal with Python 3.12."""

from webapp.chat import PolimiChat


def main():
    try:
        chat = PolimiChat()
    except (ImportError, OSError, RuntimeError) as error:
        print(f"Could not open the regulations chat: {error}")
        print("Install requirements-chat.txt and keep the three PDFs in the repository folder.")
        return 1

    print("Polimi Study Plan Assistant · 2026/27")
    print("Ask about Computer Science and Engineering, Architecture, or Electrical Engineering.")
    print("Type /new to reset programme and course context, or /quit to exit.")

    while True:
        try:
            message = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if message.casefold() == "/quit":
            return 0
        if message.casefold() == "/new":
            chat.reset()
            print("Assistant: Ready for a new question.")
            continue
        if not message:
            continue

        try:
            reply = chat.ask(message)
        except (OSError, RuntimeError) as error:
            print(f"Assistant: The local search could not finish: {error}")
            continue

        print(f"Assistant: {reply['answer']}")
        print(f"Action: {reply['action']}")
        for source in reply["sources"]:
            print(f"  [{source['number']}] {source['pdf']}, PDF page {source['page']} · {source['section']}")


if __name__ == "__main__":
    raise SystemExit(main())
