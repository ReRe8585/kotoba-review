FROM python:3.13.15-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY . .
EXPOSE 5000
CMD ["flask", "--app", "app:create_app", "run", "--debug", "--no-debugger", "--host=0.0.0.0", "--port=5000"]
