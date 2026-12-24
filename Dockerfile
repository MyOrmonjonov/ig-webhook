FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py db.py llm.py kb_selector.py serve.py ./
COPY templates ./templates
COPY static ./static

EXPOSE 5000

# Flask dev server emas — waitress (production WSGI server) orqali ishga tushadi.
CMD ["python", "serve.py"]
