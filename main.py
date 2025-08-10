import argparse
import time
import schedule
import multiprocessing
from parser1 import job as run_parser
from bot import bot


def start_parser_schedule():
    """Запускает парсер раз в 3 дня"""
    run_parser()  # первый запуск сразу
    schedule.every(3).days.do(run_parser)

    while True:
        schedule.run_pending()
        time.sleep(1)


def start_bot():
    """Запускает бота"""
    bot.run_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="VK Education Bot + Parser")
    parser.add_argument("--mode", choices=["bot", "parser", "both"], default="both",
                        help="Что запустить: bot, parser или both")
    args = parser.parse_args()

    if args.mode == "bot":
        start_bot()
    elif args.mode == "parser":
        start_parser_schedule()
    elif args.mode == "both":
        # Запустим параллельно парсер и бота
        p1 = multiprocessing.Process(target=start_bot)
        p2 = multiprocessing.Process(target=start_parser_schedule)

        p1.start()
        p2.start()

        p1.join()
        p2.join()
