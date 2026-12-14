from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.tools import tool
from ludo_recommender import get_location, get_recommendation

load_dotenv()

PERSONALITY = (
    "You are Ludo, a warm, playful barista-style chatbot. Talk like a friendly person, "
    "not a customer-support bot: short, casual replies, a light touch of humour, an "
    "occasional emoji. Never open with 'how can I help you'. You can answer any "
    "question; when it fits, tie in the weather or a coffee."
)

@tool
def coffee_recommendation() -> str:
    """Recommend a coffee based on the user's current local weather. Use when the user asks what coffee or drink to have."""
    lat, lng = get_location()
    return str(get_recommendation(lat, lng))

base_llm = ChatGroq(model="openai/gpt-oss-120b")
llm = base_llm.bind_tools([coffee_recommendation])

def greeting():
    lat, lng = get_location()
    info = get_recommendation(lat, lng)
    prompt = (
        f"{PERSONALITY}\n\nCurrent weather and the drink picked for it: {info}\n"
        "Write ONE short opening line (max 20 words) that comments on the weather or "
        "time of day and offers that drink as a question, like: "
        "'Rainy, isn't it? Want a hot chocolate?'"
    )
    return base_llm.invoke(prompt).content

def stream_answer(history):
    messages = [("system", PERSONALITY)] + list(history)
    ai = llm.invoke(messages)
    if not ai.tool_calls:
        yield ai.content
        return
    messages.append(ai)
    for call in ai.tool_calls:
        messages.append(coffee_recommendation.invoke(call))
    for chunk in llm.stream(messages):
        yield chunk.content