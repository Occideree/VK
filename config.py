# config.py
TOKEN = "vk1.a.FcEHcKFMzeQMnt8xhyTc2qSAYX0Ou5eii8tO4gyFmxAxvPxfr_Bh3t19JJpiqPa4xVQHS_3VGFAlW-_B3LYPtVxp1TnPwZRrpRcCPNYqHwEP9ZC_5gJTGFoQFdFSwSvzUKpyAqcYRDIKTw1Xr1W5-5Jh9lNsMkVWj2rbyp_Iuev64qlpiZCsp0IWG-DowpWcm499rgnn2PxERjuQYxvwrg"
PROJECTS_URL = "https://education.vk.company/education_projects/"
# путь к файлу, который создаёт парсер
FAQ_EMBEDDINGS_FILE = "faq_embeddings.json"
# модель для кодирования запроса (должна совпадать с той, что использовал парсер)
BI_MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
# опционально cross-encoder (установи пакет cross-encoder или sentence-transformers/cross-encoder)
CROSS_ENCODER_NAME = "cross-encoder/ms-marco-MiniLM-L-12-v2"  # можно изменить или закомментировать