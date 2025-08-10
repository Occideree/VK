import requests
from bs4 import BeautifulSoup, Tag
import json
from urllib.parse import urljoin, urlparse
import time
import schedule
import re
from sentence_transformers import SentenceTransformer
from playwright.sync_api import sync_playwright
BASE_URL = "https://education.vk.company/"

# Загружаем модель для создания эмбеддингов
model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")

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
    allowed_chars_pattern = re.compile(r'[^a-zA-Zа-яА-ЯёЁ0-9\s.,!?;:\-—()]+')
    cleaned = allowed_chars_pattern.sub('', text)
    cleaned = re.sub(r'\s+', ' ', cleaned)
    return cleaned.strip()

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
        faq_data = []
        faq_data.extend(parse_faq_by_parent_text(soup, url))
        return faq_data
    except Exception as e:
        print(f"Ошибка при парсинге FAQ {url}: {e}")
        return []

def parse_projects_from_page(soup):
    projects = []
    try:
        project_cards = soup.find_all("div")

        for card in project_cards:
            title_el = card.find("div", class_="js-store-prod-name")
            desc_el = card.find("div", class_="js-store-prod-descr")
            link = card.get("data-product-url", "").strip()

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
        print(f"Ошибка при парсинге проектов: {e}")
        return []

def parse_internships_from_page(soup, base_url):
    internships = []
    cards = soup.find_all("a", class_=lambda x: x and x.startswith("CommandsCard"))
    for card in cards:
        print(card)
        try:
            href = card.get('href', '')
            full_link = urljoin(base_url, href)

            company = card.find("div", class_="CommandsCard__projectName")
            company_name = company.get_text(strip=True) if company else ""

            direction = card.find("div", class_="CommandsCard__direction")
            direction_text = direction.get_text(strip=True) if direction else ""

            date_div = card.find("div", class_="CommandsCard__eventDate")
            dates = date_div.get_text(strip=True) if date_div else ""

            position_h3 = card.find("h3", class_="next-va5gv3")
            position = position_h3.get_text(strip=True) if position_h3 else ""

            tech_stack_divs = card.find_all("div", class_="CommandsCard__technologyStackItem")
            tech_stack = [div.get_text(strip=True) for div in tech_stack_divs]

            # Дополнительно: город, формат работы, занятость
            footer_items = card.find_all("div", class_="CommandsCard__footerItem")
            city = format_work = employment = ""
            for item in footer_items:
                name_field = item.find("div", class_="CommandsCard__footerNameField")
                value_field = item.find("div", class_="CommandsCard__footerValueField")
                if not name_field or not value_field:
                    continue
                name_text = name_field.get_text(strip=True).lower()
                value_text = value_field.get_text(strip=True)
                if "город" in name_text:
                    city = value_text
                elif "формат" in name_text:
                    format_work = value_text
                elif "занятость" in name_text:
                    employment = value_text

            internships.append({
                "company": company_name,
                "direction": direction_text,
                "dates": dates,
                "position": position,
                "technologies": tech_stack,
                "city": city,
                "work_format": format_work,
                "employment": employment,
                "link": full_link
            })
        except Exception as e:
            print(f"Ошибка при парсинге стажировки: {e}")
    return internships
def job():
    print("Начинаем сбор данных с сайта VK Education...")

    all_links = get_all_links(BASE_URL)
    print(f"Найдено {len(all_links)} ссылок.")

    full_faq = []
    full_projects = []
    full_internships=[]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()

        for i, link in enumerate(all_links):
            print(f"[{i + 1}/{len(all_links)}] Обрабатываем {link}")

            if 'news' in link:
                print("Пропускаем новостные страницы.")
                continue
            faqs = []
            try:
                page = context.new_page()
                page.goto(link, wait_until="networkidle")
                html = page.content()
                page.close()

                soup = BeautifulSoup(html, "html.parser")
                iframes = soup.find_all("iframe")
                for iframe in iframes:

                    if iframe and iframe.has_attr("src"):
                        iframe_src = iframe["src"]
                        print(f"Парсим содержимое iframe: {iframe_src}")

                        # Открываем новую страницу с iframe URL
                        try:
                            iframe_page = context.new_page()
                            iframe_page.goto(iframe_src, wait_until="networkidle")
                            iframe_page.wait_for_timeout(2000)

                            iframe_html = iframe_page.content()
                            iframe_soup = BeautifulSoup(iframe_html, "html.parser")

                            # Тут делаем парсинг содержимого iframe, например:
                            faqs = parse_faq_by_parent_text(iframe_soup, iframe_src)
                            full_faq.extend(faqs)

                            iframe_page.close()
                        except:
                            pass
                    # Если iframe нет, парсим обычный контент страницы


                if 'https://education.vk.company/education_projects' in link:
                    try:
                        iframes = soup.find_all("iframe")
                        for iframe in iframes:

                            if iframe and iframe.has_attr("src"):
                                iframe_src = iframe["src"]
                                print(f"Парсим содержимое iframe: {iframe_src}")

                                # Открываем новую страницу с iframe URL
                                try:
                                    iframe_page = context.new_page()
                                    iframe_page.goto(iframe_src, wait_until="networkidle")
                                    iframe_page.wait_for_timeout(2000)

                                    iframe_html = iframe_page.content()
                                    iframe_soup = BeautifulSoup(iframe_html, "html.parser")

                                    # Тут делаем парсинг содержимого iframe, например:
                                    projects = parse_projects_from_page(iframe_soup)
                                    full_projects.extend(projects)

                                    iframe_page.close()
                                except:
                                    pass
                    except Exception as e:
                        print(f"Ошибка при парсинге проектов с {link}: {e}")
                if 'https://internship.vk.company/internship' in link:
                    try:
                        internships = parse_internships_from_page(soup, link)
                        full_internships.extend(internships)
                    except Exception as e:
                        print(f"Ошибка при парсинге проектов с {link}: {e}")
                faqs.extend(parse_faq_by_parent_text(soup, link))
                full_faq.extend(faqs)

            except Exception as e:
                print(f"Ошибка при обработке страницы {link} с Playwright: {e}")

            time.sleep(0.2)

        browser.close()
    # Сохраняем FAQ
    if full_internships:
        internships_texts = []
        for intern in full_internships:
            internships_texts.append(
                f"- {intern['position']} в {intern['company']} ({intern['city']}) — {intern['link']}")
        answer_text = "Сейчас доступны следующие стажировки:\n" + "\n".join(
            internships_texts) + "\n\nПолный список смотрите на https://internship.vk.company/internship"

        full_faq.append({
            "question": "Какие стажировки сейчас доступны?",
            "answer": answer_text,
            "source": BASE_URL
        })
    if full_projects:
        projects_list_str = ""
        for proj in full_projects:
            projects_list_str += f"- {proj['title']}: {proj['description']} \n"
        projects_list_str += "\nИ многое другое доступно на странице https://education.vk.company/education_projects"

        special_question = {
            "question": "Какие проекты сейчас доступны?",
            "answer": projects_list_str,
            "source": "https://education.vk.company/education_projects"
        }
        full_faq.append(special_question)
    with open("faq_data.json", "w", encoding="utf-8") as f:
        json.dump(full_faq, f, ensure_ascii=False, indent=2)
    with open("internships_data.json", "w", encoding="utf-8") as f:
        json.dump(full_internships, f, ensure_ascii=False, indent=2)
    # Создаём эмбеддинги для вопросов
    search_texts = [f"Q: {item['question']}\nA: {item['answer']}" for item in full_faq]
    embeddings = model.encode(search_texts, convert_to_numpy=True)

    faq_with_embeddings = []
    for item, emb in zip(full_faq, embeddings):
        faq_with_embeddings.append({
            "question": item["question"],
            "answer": item["answer"],
            "source": item["source"],
            "search_text": f"Q: {item['question']}\nA: {item['answer']}",
            "embedding": emb.tolist()
        })

    # Сохраняем с эмбеддингами
    with open("faq_embeddings.json", "w", encoding="utf-8") as f:
        json.dump(faq_with_embeddings, f, ensure_ascii=False, indent=2)

    # Сохраняем проекты
    with open("projects_data.json", "w", encoding="utf-8") as f:
        json.dump(full_projects, f, ensure_ascii=False, indent=2)

    print(f"Собрано всего {len(full_faq)} вопросов и ответов.")
    print(f"Собрано всего {len(full_projects)} проектов.")
    print("Эмбеддинги сохранены в faq_embeddings.json")

if __name__ == "__main__":
    job()
    schedule.every(3).days.do(job)
    print("Парсер запущен. Ожидаем следующего запуска через 3 дня.")
    while True:
        schedule.run_pending()
        time.sleep(1)
