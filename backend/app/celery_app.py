"""
Celery application for background tasks.

Tasks:
- analyze_lyrics_task: NLP analysis of song lyrics
- generate_fingerprint_task: Audio fingerprint generation
- update_track_features_task: Update track feature vectors for recommendations
- retrain_recommendations_task: Periodic retraining of collaborative filtering
"""
import logging
from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

celery_app = Celery(
    "music_service",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL.replace("/0", "/1"),
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)

# Periodic tasks
celery_app.conf.beat_schedule = {
    "retrain-recommendations-daily": {
        "task": "app.celery_app.retrain_recommendations_task",
        "schedule": crontab(hour=3, minute=0),  # Every day at 3 AM
    },
}


def _get_sync_session():
    """Create a synchronous database session for Celery tasks."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(settings.DATABASE_URL_SYNC)
    Session = sessionmaker(bind=engine)
    return Session()


@celery_app.task(name="app.celery_app.analyze_lyrics_task", bind=True, max_retries=3)
def analyze_lyrics_task(self, lyrics_id: str):
    """Run NLP analysis on lyrics and save results."""
    try:
        from app.models.lyrics import Lyrics, LyricsAnalysis
        from app.ml.nlp_analyzer import analyze_lyrics_full
        from sqlalchemy import select
        import uuid

        session = _get_sync_session()
        try:
            result = session.execute(
                select(Lyrics).where(Lyrics.id == uuid.UUID(lyrics_id))
            )
            lyrics = result.scalar_one_or_none()

            if not lyrics:
                logger.error(f"Lyrics {lyrics_id} not found")
                return {"status": "error", "detail": "Lyrics not found"}

            # Run NLP analysis
            analysis_data = analyze_lyrics_full(lyrics.text)

            # Check if analysis already exists
            existing = session.execute(
                select(LyricsAnalysis).where(LyricsAnalysis.lyrics_id == lyrics.id)
            )
            analysis = existing.scalar_one_or_none()

            if analysis:
                # Update existing
                analysis.sentiment_score = analysis_data["sentiment_score"]
                analysis.sentiment_label = analysis_data["sentiment_label"]
                analysis.keywords = analysis_data["keywords"]
                analysis.topics = analysis_data["topics"]
                analysis.emotions = analysis_data["emotions"]
            else:
                # Create new
                analysis = LyricsAnalysis(
                    lyrics_id=lyrics.id,
                    sentiment_score=analysis_data["sentiment_score"],
                    sentiment_label=analysis_data["sentiment_label"],
                    keywords=analysis_data["keywords"],
                    topics=analysis_data["topics"],
                    emotions=analysis_data["emotions"],
                )
                session.add(analysis)

            # Update track feature vector
            _update_track_features_sync(session, str(lyrics.track_id), analysis_data)

            session.commit()
            logger.info(f"Lyrics analysis completed for {lyrics_id}")
            return {"status": "success", "lyrics_id": lyrics_id}
        finally:
            session.close()

    except Exception as e:
        logger.error(f"Lyrics analysis failed: {e}")
        raise self.retry(exc=e, countdown=60)


@celery_app.task(name="app.celery_app.generate_fingerprint_task", bind=True, max_retries=3)
def generate_fingerprint_task(self, track_id: str):
    """Generate audio fingerprint for a track."""
    try:
        from app.models.track import Track
        from app.models.fingerprint import AudioFingerprint
        from app.services.s3_service import S3Service
        from app.ml.fingerprint import generate_fingerprint
        from sqlalchemy import select
        import uuid

        session = _get_sync_session()
        try:
            result = session.execute(
                select(Track).where(Track.id == uuid.UUID(track_id))
            )
            track = result.scalar_one_or_none()

            if not track or not track.audio_key:
                logger.error(f"Track {track_id} not found or no audio")
                return {"status": "error", "detail": "Track or audio not found"}

            # Download audio from S3
            s3 = S3Service()
            s3_response = s3.get_file(track.audio_key)
            audio_data = s3_response["Body"].read()

            # Generate fingerprint
            fp_result = generate_fingerprint(audio_data)

            if not fp_result:
                logger.error(f"Fingerprint generation failed for track {track_id}")
                return {"status": "error", "detail": "Fingerprint generation failed"}

            # Save fingerprint
            fp = AudioFingerprint(
                track_id=uuid.UUID(track_id),
                fingerprint_hash=fp_result["fingerprint"],
                duration=fp_result.get("duration", 0),
            )
            session.add(fp)
            session.commit()

            logger.info(f"Fingerprint generated for track {track_id}")
            return {"status": "success", "track_id": track_id}
        finally:
            session.close()

    except Exception as e:
        logger.error(f"Fingerprint generation failed: {e}")
        raise self.retry(exc=e, countdown=60)


def _update_track_features_sync(session, track_id: str, analysis_data: dict):
    """Update track feature vector (synchronous, for use in Celery tasks)."""
    from app.models.track import Track
    from app.ml.recommender import build_track_feature_vector
    from sqlalchemy import select
    import uuid

    result = session.execute(
        select(Track).where(Track.id == uuid.UUID(track_id))
    )
    track = result.scalar_one_or_none()

    if track:
        feature_vector = build_track_feature_vector(
            genre=track.genre,
            bpm=track.bpm,
            sentiment_score=analysis_data.get("sentiment_score"),
            topics=analysis_data.get("topics"),
            duration=track.duration,
        )
        track.feature_vector = feature_vector


@celery_app.task(name="app.celery_app.update_track_features_task")
def update_track_features_task(track_id: str):
    """Update feature vector for a specific track."""
    from app.models.track import Track
    from app.models.lyrics import Lyrics, LyricsAnalysis
    from app.ml.recommender import build_track_feature_vector
    from sqlalchemy import select
    import uuid

    session = _get_sync_session()
    try:
        result = session.execute(
            select(Track).where(Track.id == uuid.UUID(track_id))
        )
        track = result.scalar_one_or_none()
        if not track:
            return

        # Get analysis data if available
        analysis_result = session.execute(
            select(LyricsAnalysis)
            .join(Lyrics, Lyrics.id == LyricsAnalysis.lyrics_id)
            .where(Lyrics.track_id == track.id)
        )
        analysis = analysis_result.scalar_one_or_none()

        sentiment_score = analysis.sentiment_score if analysis else None
        topics = analysis.topics if analysis else None

        feature_vector = build_track_feature_vector(
            genre=track.genre,
            bpm=track.bpm,
            sentiment_score=sentiment_score,
            topics=topics,
            duration=track.duration,
        )
        track.feature_vector = feature_vector
        session.commit()
    finally:
        session.close()


@celery_app.task(name="app.celery_app.retrain_recommendations_task")
def retrain_recommendations_task():
    """Periodic task: update all track feature vectors."""
    from app.models.track import Track
    from sqlalchemy import select

    logger.info("Starting recommendation retraining...")
    session = _get_sync_session()
    try:
        result = session.execute(select(Track.id))
        track_ids = [str(r[0]) for r in result.all()]

        for track_id in track_ids:
            update_track_features_task.delay(track_id)

        logger.info(f"Queued {len(track_ids)} tracks for feature update")
        return {"status": "success", "tracks_queued": len(track_ids)}
    finally:
        session.close()
