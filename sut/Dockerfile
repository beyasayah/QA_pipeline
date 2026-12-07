FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY sut ./sut
EXPOSE 8000
CMD ["uvicorn", "sut.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
