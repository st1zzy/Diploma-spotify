"""
Скрипт для batch-загрузки синхронизированных текстов (LRC) из LRCLIB API.
Запускать из директории research/notebooks/:
    python3 run_lrc_fetch.py
"""
import json
import logging
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from tqdm import tqdm

SEED = 42
np.random.seed(SEED)

DATA_DIR = Path('../data')
LRC_DIR = Path('../lrc_files')
LRC_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    filename=str(LRC_DIR / 'errors.log'),
    level=logging.WARNING,
    format='%(asctime)s %(levelname)s: %(message)s',
)
logger = logging.getLogger('lrc_fetch')

LRCLIB_BASE = 'https://lrclib.net/api'
SESSION = requests.Session()
SESSION.headers.update({
    'User-Agent': 'DiplomResearch/1.0 (https://github.com/diploma-music-service)',
})


def sanitize_filename(text: str, max_len: int = 80) -> str:
    text = re.sub(r'[^\w\s\-]', '', text)
    text = re.sub(r'\s+', '_', text.strip())
    return text[:max_len]


def _pick_best(results: list[dict], target_duration: float = None) -> dict | None:
    if not results:
        return None
    synced = [r for r in results if r.get('syncedLyrics')]
    if not synced:
        return None
    if target_duration and target_duration > 0:
        synced.sort(key=lambda r: abs((r.get('duration') or 0) - target_duration))
    return synced[0]


def fetch_lrc(artist: str, song: str, duration_sec: float = None) -> dict | None:
    # Попытка 1: точный поиск
    try:
        resp = SESSION.get(
            f'{LRCLIB_BASE}/search',
            params={'track_name': song, 'artist_name': artist},
            timeout=10,
        )
        if resp.status_code == 200:
            results = resp.json()
            best = _pick_best(results, duration_sec)
            if best:
                return best
    except Exception as e:
        logger.warning(f'Ошибка поиска {artist} - {song}: {e}')

    # Попытка 2: свободный текст
    try:
        resp = SESSION.get(
            f'{LRCLIB_BASE}/search',
            params={'q': f'{artist} {song}'},
            timeout=10,
        )
        if resp.status_code == 200:
            results = resp.json()
            best = _pick_best(results, duration_sec)
            if best:
                return best
    except Exception as e:
        logger.warning(f'Ошибка fallback {artist} - {song}: {e}')

    return None


def parse_lrc(synced_text: str) -> list[tuple[float, str]]:
    lines = []
    for line in synced_text.strip().split('\n'):
        m = re.match(r'\[(\d+):(\d+\.?\d*)\]\s*(.*)', line)
        if m:
            minutes = int(m.group(1))
            seconds = float(m.group(2))
            text = m.group(3).strip()
            timestamp = minutes * 60 + seconds
            if text:
                lines.append((round(timestamp, 2), text))
    return lines


def main():
    df = pd.read_csv(DATA_DIR / 'sample_5k.csv')
    print(f'Загружено {len(df)} песен')

    # Checkpoint: если уже есть частичные результаты
    checkpoint_path = DATA_DIR / 'lrc_checkpoint.json'
    if checkpoint_path.exists():
        with open(checkpoint_path) as f:
            checkpoint = json.load(f)
        start_idx = checkpoint.get('last_idx', 0) + 1
        has_lrc = checkpoint.get('has_lrc', [])
        lrc_paths = checkpoint.get('lrc_paths', [])
        synced_raw = checkpoint.get('synced_raw', [])
        found = checkpoint.get('found', 0)
        not_found = checkpoint.get('not_found', 0)
        print(f'Восстановлено с checkpoint: idx={start_idx}, found={found}, not_found={not_found}')
    else:
        start_idx = 0
        has_lrc = []
        lrc_paths = []
        synced_raw = []
        found = 0
        not_found = 0

    errors = 0
    DELAY = 0.3

    for idx in tqdm(range(start_idx, len(df)), initial=start_idx, total=len(df), desc='LRC'):
        row = df.iloc[idx]
        artist = str(row['artist'])
        song = str(row['song'])
        dur = row.get('duration_sec', None)

        try:
            result = fetch_lrc(artist, song, dur)
        except Exception as e:
            logger.error(f'Ошибка [{idx}] {artist} - {song}: {e}')
            result = None
            errors += 1

        if result and result.get('syncedLyrics'):
            synced_text = result['syncedLyrics']
            safe_name = sanitize_filename(f'{artist}_{song}')
            lrc_path = LRC_DIR / f'{safe_name}.lrc'
            lrc_path.write_text(synced_text, encoding='utf-8')

            has_lrc.append(True)
            lrc_paths.append(str(lrc_path))
            synced_raw.append(synced_text)
            found += 1
        else:
            has_lrc.append(False)
            lrc_paths.append('')
            synced_raw.append('')
            not_found += 1

        time.sleep(DELAY)

        # Checkpoint каждые 200 треков
        if (idx + 1) % 200 == 0:
            pct = found / (found + not_found) * 100
            print(f'  [{idx+1}/{len(df)}] Найдено: {found}, не найдено: {not_found} ({pct:.1f}%)')
            with open(checkpoint_path, 'w') as f:
                json.dump({
                    'last_idx': idx,
                    'has_lrc': has_lrc,
                    'lrc_paths': lrc_paths,
                    'synced_raw': synced_raw,
                    'found': found,
                    'not_found': not_found,
                }, f)

    print(f'\n=== ИТОГО ===')
    print(f'Найдено LRC: {found} ({found/len(df)*100:.1f}%)')
    print(f'Не найдено: {not_found}')
    print(f'Ошибок: {errors}')

    # Сохраняем результат
    df['has_lrc'] = has_lrc
    df['lrc_path'] = lrc_paths
    df['synced_lyrics_raw'] = synced_raw

    def safe_parse_lrc(raw: str) -> str:
        if not raw:
            return ''
        parsed = parse_lrc(raw)
        return json.dumps(parsed, ensure_ascii=False) if parsed else ''

    df['lrc_parsed'] = df['synced_lyrics_raw'].apply(safe_parse_lrc)

    out_path = DATA_DIR / 'sample_5k_with_lrc.csv'
    df.to_csv(out_path, index=False)
    print(f'Сохранено: {out_path}')
    print(f'Размер: {out_path.stat().st_size / 1e6:.1f} МБ')

    # Удаляем checkpoint
    if checkpoint_path.exists():
        checkpoint_path.unlink()

    # Статистика
    lrc_lens = df[df['has_lrc']]['lrc_parsed'].apply(
        lambda x: len(json.loads(x)) if x else 0
    )
    if len(lrc_lens) > 0:
        print(f'\nСтрок в LRC (для найденных):')
        print(f'  Среднее: {lrc_lens.mean():.0f}')
        print(f'  Медиана: {lrc_lens.median():.0f}')


if __name__ == '__main__':
    main()
