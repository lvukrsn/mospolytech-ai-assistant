async def answer_question(question: str) -> str:
    """
    Prepare an answer to a student's question.

    The LLM and university knowledge base will be connected here in a
    later development step. Until then, the bot must not invent facts.
    """
    return (
        "Пока я не подключён к базе знаний университета и не могу "
        "достоверно ответить на этот вопрос. Эта функция появится "
        "в следующих версиях."
    )
