import json
import numpy as np
import re
from vkbottle import Bot, Keyboard, Text
from vkbottle.bot import Message
from sentence_transformers import SentenceTransformer


import config

# ---------- Настройки ----------
TOP_K = 5
CROSS_ENCODER_THRESHOLD = 0.55   # пороги можно подбирать эмпирически
BI_SIM_THRESHOLD = 0.45
DEBUG = True

# ---------- Загружаем модели ----------
print("[bot] Загружаем bi-encoder модель...")
bi_model = SentenceTransformer(config.BI_MODEL_NAME)
start_keyboard = (
    Keyboard(one_time=True)  # клавиатура исчезнет после нажатия
    .add(Text("Начать"))  # кнопка с текстом "Начать" и цветом основной
)
# Попытка загрузить cross-encoder (опционально)
cross_model = None
try:
    from sentence_transformers import CrossEncoder  # if installed as cross-encoder package
    print("[bot] Загружаем cross-encoder модель для rerank...")
    cross_model = CrossEncoder(config.CROSS_ENCODER_NAME)
except Exception:
    try:
        # fallback: sentence_transformers CrossEncoder class (if sentence-transformers >= 2.x has it)
        from sentence_transformers.cross_encoder import CrossEncoder as STCross
        print("[bot] Загружаем cross-encoder (sentence-transformers)...")
        cross_model = STCross(config.CROSS_ENCODER_NAME)
    except Exception:
        print("[bot] Cross-encoder недоступен. Реранк по cross-encoder отключён.")

# ---------- Загружаем FAQ с эмбеддингами ----------
print("[bot] Загружаем FAQ и эмбеддинги из", config.FAQ_EMBEDDINGS_FILE)
with open(config.FAQ_EMBEDDINGS_FILE, "r", encoding="utf-8") as f:
    faq_data = json.load(f)

# faq_data: list of {question, answer, source, embedding: [..]}
questions = [item["question"] for item in faq_data]
answers = [item["answer"] for item in faq_data]
sources = [item.get("source", "") for item in faq_data]
embeddings = np.array([np.array(item["embedding"], dtype=np.float32) for item in faq_data])
# precompute norms for faster cosine
emb_norms = np.linalg.norm(embeddings, axis=1)

print(f"[bot] Загружено {len(faq_data)} FAQ записей.")

# ---------- Утилиты ----------
def cosine_sim_query(q_vec: np.ndarray, db_vecs: np.ndarray, db_norms: np.ndarray):
    # q_vec: (d,), db_vecs: (n,d)
    q_norm = np.linalg.norm(q_vec)
    if q_norm == 0:
        return np.zeros(len(db_norms))
    sims = np.dot(db_vecs, q_vec) / (db_norms * q_norm + 1e-10)
    return sims

PROFANITY = [    "дурак", "идиот", "блин", "черт", "хрен", "тупой", "дура", "сволочь",
    "мерзавец", "негодяй", "скотина", "подлец", "злюка", "гад", "придурок",
    "лох", "козёл", "жопа", "пиздец", "блядь", "сука", "хуй",
    "пидор", "ебать", "ебаный", "мудак", "гандон", "срать", "выебать",
    "залупа", "манда", "пизда", "хер", "блять",]  # дополни
PROF_PAT = re.compile(r"\b(" + "|".join(re.escape(w) for w in PROFANITY) + r")\b", re.I)
CLOSED_QUESTIONS_RE = re.compile(r"\b(ли|можно ли|возможно ли|попаду ли|могу ли|есть ли шанс|какие шансы)\b", re.I)

def contains_profanity(text: str) -> bool:
    return bool(PROF_PAT.search(text))

def is_closed_question(text: str) -> bool:
    return bool(CLOSED_QUESTIONS_RE.search(text))

def derive_yes_no_from_answer(answer: str):
    a = answer.lower()
    negative = ["нет", "невозможно", "не получится", "не получится", "не сможет", "не попадает", "не попаду"]
    positive = ["возможн", "приоритет", "есть шанс", "получают доступ", "более", "попадают", "работают"]
    for p in negative:
        if p in a:
            return "Нет. " + answer
    for p in positive:
        if p in a:
            print(p)
            return "Да. " + answer
    return None

# ---------- VK BOT ----------
bot = Bot(token=config.TOKEN)
@bot.on.message(text=["привет", "старт", "/start", "Начать"])
async def start_handler(message: Message):
    await message.answer(
        "Привет! Я бот VK Education Projects. Задавай вопросы по сайту VK Education, я постараюсь помочь.",
        keyboard=start_keyboard
    )

@bot.on.message()
async def handler(message: Message):
    text = (message.text or "").strip()
    if not text:
        await message.answer("Напиши, пожалуйста, вопрос — я постараюсь ответить.")
        return

    # profanity
    if contains_profanity(text):
        await message.answer("⚠️ Пожалуйста, формулируйте вопрос корректно без оскорблений.")
        return

    # encode query
    q_vec = bi_model.encode([text], convert_to_numpy=True)[0]

    # cosine similarity
    sims = cosine_sim_query(q_vec, embeddings, emb_norms)
    # get top-K indices by bi-encoder
    top_k_idx = np.argsort(-sims)[:TOP_K]
    top_k_scores = sims[top_k_idx]

    if DEBUG:
        print("=== debug ===")
        print("query:", text)
        for i, idx in enumerate(top_k_idx):
            print(f"  rank {i+1}: idx={idx} bi_sim={top_k_scores[i]:.3f} q='{questions[idx][:80]}'")
        print("=============")

    # quick fallback if top bi sim too low
    if top_k_scores[0] < BI_SIM_THRESHOLD:
        await message.answer(
            "Извини, я не уверен в ответе. Пожалуйста, уточни вопрос или посмотри информацию на официальном сайте:\n"
            "https://education.vk.company/projects/"
        )
        return

    # Если есть cross-encoder — rerank top-K
    final_idx = top_k_idx[0]
    final_score = float(top_k_scores[0])
    rerank_debug = None
    if cross_model is not None:
        pairs = []
        idx_map = []
        for idx in top_k_idx:
            candidate_text = f"Q: {questions[idx]}\nA: {answers[idx]}"
            pairs.append((text, candidate_text))
            idx_map.append(idx)

        try:
            cross_scores = cross_model.predict(pairs)

            # Нормируем оценки cross-encoder в диапазон [0, 1]
            cross_scores_norm = cross_scores

            alpha = 0.25  # вес bi-encoder
            beta = 0.75  # вес cross-encoder

            combined_scores = alpha * top_k_scores + beta * cross_scores_norm/10
            best_pos = int(np.argmax(combined_scores))

            final_idx = idx_map[best_pos]
            final_score = float(combined_scores[best_pos])
            rerank_debug = list(zip(idx_map, top_k_scores, cross_scores_norm, combined_scores))

            if DEBUG:
                print("Combined rerank scores:", rerank_debug)

        except Exception as e:
            print("Cross-encoder failed:", e)

    # Если вопрос закрытый (Да/Нет) — попробуем вывести прямой ответ
    if is_closed_question(text):
        yn = derive_yes_no_from_answer(answers[final_idx])
        if yn:
            resp = yn
            if sources[final_idx]:
                resp += f"\n\nИсточник: {sources[final_idx]}"
            await message.answer(resp)
            return

    # если rerank доступен — сравним с порогом, иначе используем bi_sim порог
    if cross_model is not None:
        if final_score < CROSS_ENCODER_THRESHOLD:
            await message.answer(
                "Не уверен в ответе. Попробуйте переформулировать вопрос или посетите страницу проекта:\n"
                "https://education.vk.company/projects/"
            )
            return
    else:
        if sims[final_idx] < BI_SIM_THRESHOLD:
            await message.answer(
                "Не уверен в ответе. Попробуйте переформулировать вопрос или посетите страницу проекта:\n"
                "https://education.vk.company/projects/"
            )
            return

    # Формируем ответ
    answer_text = answers[final_idx]
    source_text = sources[final_idx]
    resp = answer_text
    if source_text:
        resp += f"\n\nИсточник: {source_text}"

    # Дополнительно — краткий лог в консоль
    if DEBUG:
        print(f"[answer] idx={final_idx} score={final_score:.3f}")

    await message.answer(resp)

if __name__ == "__main__":
    print("[bot] Запуск бота...")
    bot.run_forever()
