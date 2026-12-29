FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY clients clients
COPY prompts prompts
RUN useradd --create-home receptionist && mkdir -p logs && chown receptionist logs
USER receptionist
EXPOSE 8000
CMD ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8000"]
