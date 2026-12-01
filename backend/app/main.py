import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.api.auth import router as auth_router
from app.api.tracks import router as tracks_router
from app.api.playlists import router as playlists_router
from app.api.streaming import router as streaming_router
from app.api.search import router as search_router
from app.api.lyrics import router as lyrics_router
from app.api.recommendations import router as recommendations_router
from app.api.recognition import router as recognition_router
from app.api.spotify import router as spotify_router
from app.api.stats import router as stats_router
from app.api.analytics import router as analytics_router
from app.api.chat import router as chat_router

settings = get_settings()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting Music Service API...")

    # Initialize S3 bucket
    try:
        from app.services.s3_service import S3Service
        S3Service()
        logger.info("S3 bucket initialized")
    except Exception as e:
        logger.warning(f"S3 initialization skipped: {e}")

    # Spectral index loads lazily on first /recognition/identify to avoid blocking startup.

    yield

    # Shutdown
    logger.info("Shutting down Music Service API...")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="""
    🎵 Music Service API with recommendations and lyrics analysis.

    ## Features
    - **Authentication**: JWT-based auth with access/refresh tokens
    - **Music Catalog**: CRUD for artists, albums, tracks
    - **Audio Streaming**: HTTP Range support for seeking
    - **Playlists**: Create and manage playlists
    - **Search**: Full-text search across tracks, artists, albums, and lyrics
    - **Lyrics Analysis**: NLP-powered sentiment analysis, keyword extraction, topic detection
    - **Recommendations**: Hybrid engine (content-based + collaborative filtering)
    - **Audio Recognition**: Identify songs from audio fragments (Shazam-like)
    """,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth_router, prefix="/api/v1")
app.include_router(tracks_router, prefix="/api/v1")
app.include_router(playlists_router, prefix="/api/v1")
app.include_router(streaming_router, prefix="/api/v1")
app.include_router(search_router, prefix="/api/v1")
app.include_router(lyrics_router, prefix="/api/v1")
app.include_router(recommendations_router, prefix="/api/v1")
app.include_router(recognition_router, prefix="/api/v1")
app.include_router(spotify_router, prefix="/api/v1")
app.include_router(stats_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")
app.include_router(chat_router, prefix="/api/v1")


@app.get("/", tags=["Health"])
async def root():
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "healthy"}
