"""
NLP Pipeline for lyrics analysis.

Provides:
- Sentiment analysis (positive/negative/neutral with score)
- Keyword extraction (KeyBERT / TF-IDF)
- Topic detection
- Emotion classification
"""
import logging
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

# Lazy-loaded models to avoid loading on import
_sentiment_pipeline = None
_keyword_model = None


def _get_sentiment_pipeline():
    """Lazy-load sentiment analysis pipeline."""
    global _sentiment_pipeline
    if _sentiment_pipeline is None:
        try:
            from transformers import pipeline

            _sentiment_pipeline = pipeline(
                "sentiment-analysis",
                model="cardiffnlp/twitter-roberta-base-sentiment-latest",
                top_k=None,
            )
            logger.info("Sentiment pipeline loaded successfully")
        except Exception as e:
            logger.warning(f"Failed to load transformer model, using fallback: {e}")
            _sentiment_pipeline = "fallback"
    return _sentiment_pipeline


def _get_keyword_model():
    """Lazy-load KeyBERT model."""
    global _keyword_model
    if _keyword_model is None:
        try:
            from keybert import KeyBERT

            _keyword_model = KeyBERT()
            logger.info("KeyBERT model loaded successfully")
        except Exception as e:
            logger.warning(f"Failed to load KeyBERT: {e}")
            _keyword_model = "fallback"
    return _keyword_model


def analyze_sentiment(text: str) -> dict:
    """
    Analyze sentiment of text.

    Returns:
        {
            "score": float (-1.0 to 1.0),
            "label": str (positive/negative/neutral),
            "details": {label: score, ...}
        }
    """
    pipeline = _get_sentiment_pipeline()

    if pipeline == "fallback":
        return _fallback_sentiment(text)

    try:
        # Truncate long texts (model has max token limit)
        truncated = text[:512]
        results = pipeline(truncated)

        if isinstance(results, list) and len(results) > 0:
            if isinstance(results[0], list):
                results = results[0]

            details = {}
            for r in results:
                label = r["label"].lower()
                details[label] = round(r["score"], 4)

            # Map to -1..1 score
            pos = details.get("positive", 0)
            neg = details.get("negative", 0)
            score = pos - neg  # range [-1, 1]

            if pos > neg and pos > details.get("neutral", 0):
                label = "positive"
            elif neg > pos and neg > details.get("neutral", 0):
                label = "negative"
            else:
                label = "neutral"

            return {
                "score": round(score, 4),
                "label": label,
                "details": details,
            }
    except Exception as e:
        logger.error(f"Sentiment analysis error: {e}")

    return _fallback_sentiment(text)


def _fallback_sentiment(text: str) -> dict:
    """Simple rule-based fallback sentiment analysis."""
    positive_words = {
        "love", "happy", "joy", "beautiful", "good", "great", "wonderful",
        "amazing", "sunshine", "smile", "laugh", "hope", "dream", "light",
        "любовь", "счастье", "радость", "красиво", "хорошо", "прекрасно",
        "мечта", "свет", "улыбка", "надежда",
    }
    negative_words = {
        "hate", "sad", "pain", "cry", "dark", "death", "alone", "broken",
        "lost", "fear", "tears", "hurt", "angry", "war", "blood",
        "ненависть", "грусть", "боль", "слёзы", "тьма", "смерть",
        "одинокий", "страх", "война",
    }

    words = set(text.lower().split())
    pos_count = len(words & positive_words)
    neg_count = len(words & negative_words)
    total = pos_count + neg_count

    if total == 0:
        return {"score": 0.0, "label": "neutral", "details": {}}

    score = (pos_count - neg_count) / total
    label = "positive" if score > 0.1 else ("negative" if score < -0.1 else "neutral")

    return {
        "score": round(score, 4),
        "label": label,
        "details": {"positive_matches": pos_count, "negative_matches": neg_count},
    }


def extract_keywords(text: str, top_n: int = 10) -> list[dict]:
    """
    Extract keywords from text using KeyBERT or TF-IDF fallback.

    Returns: [{"word": str, "score": float}, ...]
    """
    model = _get_keyword_model()

    if model != "fallback":
        try:
            keywords = model.extract_keywords(
                text,
                keyphrase_ngram_range=(1, 2),
                stop_words="english",
                top_n=top_n,
                use_mmr=True,
                diversity=0.5,
            )
            return [
                {"word": kw[0], "score": round(float(kw[1]), 4)}
                for kw in keywords
            ]
        except Exception as e:
            logger.error(f"KeyBERT extraction error: {e}")

    return _fallback_keywords(text, top_n)


def _fallback_keywords(text: str, top_n: int = 10) -> list[dict]:
    """TF-IDF based keyword extraction fallback."""
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer

        # Split text into sentences as documents
        sentences = [s.strip() for s in text.replace("\n", ". ").split(". ") if s.strip()]
        if len(sentences) < 2:
            sentences = text.split("\n")
            sentences = [s.strip() for s in sentences if s.strip()]

        if not sentences:
            return []

        vectorizer = TfidfVectorizer(
            max_features=100,
            stop_words="english",
            ngram_range=(1, 2),
        )
        tfidf_matrix = vectorizer.fit_transform(sentences)
        feature_names = vectorizer.get_feature_names_out()

        # Average TF-IDF scores across all sentences
        avg_scores = np.asarray(tfidf_matrix.mean(axis=0)).flatten()
        top_indices = avg_scores.argsort()[-top_n:][::-1]

        return [
            {"word": feature_names[i], "score": round(float(avg_scores[i]), 4)}
            for i in top_indices
            if avg_scores[i] > 0
        ]
    except Exception as e:
        logger.error(f"TF-IDF fallback error: {e}")
        return []


def detect_topics(text: str, n_topics: int = 5) -> list[dict]:
    """
    Detect topics in lyrics text.

    Returns: [{"topic": str, "score": float}, ...]
    """
    # Predefined music-related topics and their keyword associations
    topic_keywords = {
        "love": ["love", "heart", "kiss", "baby", "darling", "romance", "together", "любовь", "сердце"],
        "heartbreak": ["break", "cry", "tears", "gone", "leave", "hurt", "pain", "miss", "слёзы", "боль"],
        "party": ["dance", "night", "club", "party", "fun", "drink", "move", "танцуй", "ночь"],
        "life": ["life", "live", "world", "time", "day", "way", "grow", "жизнь", "мир", "время"],
        "rebellion": ["fight", "free", "fire", "burn", "rage", "rebel", "stand", "борьба", "свобода"],
        "nostalgia": ["remember", "old", "back", "young", "memory", "past", "home", "память", "назад"],
        "spirituality": ["god", "soul", "heaven", "angel", "pray", "faith", "spirit", "душа", "бог"],
        "nature": ["sun", "rain", "sky", "sea", "wind", "mountain", "river", "солнце", "дождь", "небо"],
        "money": ["money", "cash", "rich", "gold", "buy", "diamond", "деньги", "золото"],
        "struggle": ["struggle", "survive", "hard", "tough", "street", "real", "hustle", "улица"],
    }

    words = set(text.lower().split())
    scores = {}

    for topic, keywords in topic_keywords.items():
        match_count = sum(1 for kw in keywords if kw in words)
        if match_count > 0:
            scores[topic] = match_count / len(keywords)

    # Sort by score and return top N
    sorted_topics = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:n_topics]

    return [
        {"topic": topic, "score": round(score, 4)}
        for topic, score in sorted_topics
        if score > 0
    ]


def detect_emotions(text: str) -> dict:
    """
    Detect emotions in text.

    Returns: {"joy": float, "sadness": float, "anger": float, ...}
    """
    emotion_keywords = {
        "joy": ["happy", "joy", "laugh", "smile", "celebrate", "fun", "радость", "счастье", "смех"],
        "sadness": ["sad", "cry", "tears", "lonely", "miss", "sorrow", "грусть", "тоска", "слёзы"],
        "anger": ["angry", "hate", "rage", "fury", "mad", "fight", "злость", "ярость", "гнев"],
        "fear": ["fear", "scared", "afraid", "terror", "panic", "dark", "страх", "ужас"],
        "surprise": ["wow", "surprise", "sudden", "unexpected", "shock", "удивление"],
        "disgust": ["disgust", "sick", "ugly", "nasty", "gross", "отвращение"],
        "anticipation": ["wait", "hope", "expect", "dream", "wish", "want", "надежда", "мечта"],
        "trust": ["trust", "believe", "faith", "loyal", "true", "honest", "доверие", "вера"],
    }

    words = text.lower().split()
    word_count = len(words) if words else 1
    emotions = {}

    for emotion, keywords in emotion_keywords.items():
        matches = sum(words.count(kw) for kw in keywords)
        emotions[emotion] = round(min(matches / (word_count * 0.1), 1.0), 4)

    return emotions


def analyze_lyrics_full(text: str) -> dict:
    """
    Run full NLP pipeline on lyrics text.

    Returns complete analysis results ready to be saved.
    """
    sentiment = analyze_sentiment(text)
    keywords = extract_keywords(text)
    topics = detect_topics(text)
    emotions = detect_emotions(text)

    return {
        "sentiment_score": sentiment["score"],
        "sentiment_label": sentiment["label"],
        "keywords": keywords,
        "topics": topics,
        "emotions": emotions,
    }
