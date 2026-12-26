FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY dragnet dragnet
RUN useradd --no-create-home --uid 10001 dragnet
USER 10001
EXPOSE 8080
# The short shutdown limit lets a new version replace this one while screens are still listening to /api/events.
CMD ["uvicorn", "dragnet.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--timeout-graceful-shutdown", "5"]
