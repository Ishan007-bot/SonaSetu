FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY pyproject.toml .
RUN mkdir app && touch app/__init__.py && pip install --no-cache-dir ".[dev]"
# Bake the PaddleOCR recognition model into the image so the demo never downloads at runtime.
ENV PADDLE_REC_MODEL=en_PP-OCRv4_mobile_rec
RUN python -c "from paddleocr import TextRecognition; TextRecognition(model_name='en_PP-OCRv4_mobile_rec')"
# M6 voice pipeline (PyAV decodes webm/ogg to 16 kHz mono; httpx calls Lyzr and Sarvam)
COPY requirements-voice.txt .
RUN pip install --no-cache-dir -r requirements-voice.txt
# /srv first on the path: the real app package wins over the empty stub pip installed above
ENV PYTHONPATH=/srv
COPY app ./app
COPY alembic.ini .
COPY alembic ./alembic
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
