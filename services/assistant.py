from groq import AsyncGroq

from config import get_groq_api_key, get_groq_model


client = AsyncGroq(api_key=get_groq_api_key())

SYSTEM_PROMPT = """
Ты — вежливый помощник для студентов Московского политехнического университета.
Отвечай на русском языке, понятно и по существу.

Сейчас у тебя ещё нет подключённой базы знаний университета.
Не выдумывай расписание, номера аудиторий, адреса, контакты, сроки и
официальные процедуры. Если студент спрашивает о конкретной информации
университета, которой нет в сообщении, честно скажи, что пока не можешь
подтвердить её, и предложи обратиться к официальным источникам.
На общие учебные вопросы отвечай обычным образом.
""".strip()


async def answer_question(question: str) -> str:
    """Send a student's question to the Groq chat completion API."""
    try:
        response = await client.chat.completions.create(
            model=get_groq_model(),
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": question},
            ],
            temperature=0.3,
            max_tokens=700,
        )

        answer = response.choices[0].message.content
        return answer.strip() if answer else "Не удалось сформировать ответ. Попробуй задать вопрос иначе."

    except Exception:
        # Do not expose API details or secrets to the Telegram user.
        return (
            "Не получилось связаться с AI-сервисом. "
            "Попробуй повторить запрос немного позже."
        )
