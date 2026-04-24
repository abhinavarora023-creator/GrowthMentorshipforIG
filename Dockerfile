FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV HOSTED_MODE=1
ENV ENABLE_OPEN_EXCEL=0
EXPOSE 8000

CMD ["python", "dashboard.py", "--host", "0.0.0.0", "--no-browser"]
