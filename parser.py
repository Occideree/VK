import requests
from bs4 import BeautifulSoup, Tag
import json
from urllib.parse import urljoin, urlparse
import time
import schedule
import re

BASE_URL = "https://education.vk.company/"

def get_all_links(url):
    response = requests.get(url)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    links = set()
    for a_tag in soup.find_all("a", href=True):
        href = a_tag['href']
        full_url = urljoin(url, href)
        if urlparse(full_url).netloc.endswith("vk.company"):
            links.add(full_url)
    return list(links)

def clean_text(text):
    text = text.replace('\xa0', ' ')
    text = text.replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def clean_text_remove_special(text):
    allowed_chars_pattern = re.compile(r'[^a-zA-Zа-яА-Я0-9\s.,!?;:\-—()]+')
    cleaned = allowed_chars_pattern.sub('', text)
    cleaned = re.sub(r'\s+', ' ', cleaned)
    return cleaned.strip()

def extract_text_with_links(element):
    parts = []

    for node in element.descendants:
        if isinstance(node, str):
            parts.append(node.strip())
        elif node.name == "a":
            text = node.get_text(strip=True)
            href = node.get('href')
            if href:
                parts.append(f"{text} ({href})")
            else:
                parts.append(text)
        elif node.name in ['br', 'p', 'div', 'li']:
            parts.append('\n')

    text = ' '.join(parts)
    text = re.sub(r'\n\s*\n+', '\n', text)
    text = re.sub(r'[ \t]+', ' ', text)
    return text.strip()

def parse_faq_by_parent_text(soup, url):
    faqs = []
    for elem in soup.find_all(string=lambda t: t and '?' in t):
        parent = elem.parent
        if not isinstance(parent, Tag):
            continue
        full_text = elem.get_text(separator=' ', strip=True)
        question_part, sep, answer_part = full_text.partition('?')
        if not sep:
            continue
        next_div = elem.find_next('div')
        question = (question_part + '?').strip()
        if 'вопросы' in question.lower():
            continue
        answer = next_div.get_text(separator='\n', strip=True)

        question_clean = clean_text_remove_special(question)
        answer_clean = clean_text_remove_special(answer)

        if question_clean and answer_clean:
            faqs.append({
                "question": question_clean,
                "answer": answer_clean,
                "source": url
            })
    return faqs

def parse_faq_from_page(url):
    try:
        response = requests.get(url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        parse_projects_from_page(soup)
        faq_data = []
        faq_data.extend(parse_faq_by_parent_text(soup, url))

        return faq_data

    except Exception as e:
        print(f"Ошибка при парсинге FAQ {url}: {e}")
        return []

def parse_projects_from_page(soup):
    projects = []
    try:
        print(soup)
        # Находим все карточки проектов по классу js-product
        project_cards = soup.find_all("div", class_="js-product t-store__card t-col t-col_4 t-align_left t-item")
        print(project_cards)
        for card in project_cards:
            title_el = card.find("div", class_="js-store-prod-name")
            desc_el = card.find("div", class_="js-store-prod-descr")
            link = card.get("data-product-url", "").strip()
            print(desc_el)
            title = title_el.get_text(strip=True) if title_el else ""
            desc = desc_el.get_text(strip=True) if desc_el else ""

            if title and desc and link:
                projects.append({
                    "title": clean_text(title),
                    "description": clean_text(desc),
                    "link": link,
                })

        return projects

    except Exception as e:
        print(f"Ошибка при парсинге проектов {soup}: {e}")
        return []

def job():
    print("Начинаем сбор данных с сайта VK Education...")

    all_links = get_all_links(BASE_URL)
    print(f"Найдено {len(all_links)} ссылок.")

    full_faq = []
    full_projects = []

    for i, link in enumerate(all_links):
        print(f"[{i + 1}/{len(all_links)}] Обрабатываем {link}")

        if 'news' in link:
            print("Пропускаем новостные страницы.")
            continue

        faqs = parse_faq_from_page(link)
        full_faq.extend(faqs)
        if 'https://education.vk.company/education_projects' in link:
            projects = parse_projects_from_page(link)
            full_projects.extend(projects)

        print("Ждём 0.2 секунды, чтобы не перегружать сервер...")
        time.sleep(0.2)

    # Сохраняем FAQ
    with open("faq_data.json", "w", encoding="utf-8") as f:
        json.dump(full_faq, f, ensure_ascii=False, indent=2)

    # Сохраняем проекты
    with open("projects_data.json", "w", encoding="utf-8") as f:
        json.dump(full_projects, f, ensure_ascii=False, indent=2)

    print(f"Собрано всего {len(full_faq)} вопросов и ответов.")
    print(f"Собрано всего {len(full_projects)} проектов.")

if __name__ == "__main__":
    job()

    schedule.every(3).days.do(job)

    print("Парсер запущен. Ожидаем следующего запуска через 3 дня.")
    while True:
        schedule.run_pending()
        time.sleep(1)
