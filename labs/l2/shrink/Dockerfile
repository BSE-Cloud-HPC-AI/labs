# Indicators report. Inherited from a colleague: "it works, do not touch".
FROM python:3.12.16-bookworm

WORKDIR /app
COPY . /app

RUN apt-get update && apt-get install -y build-essential git curl vim
RUN pip install -r requirements.txt

ENV PYTHONUNBUFFERED=1
CMD ["python", "report.py"]
