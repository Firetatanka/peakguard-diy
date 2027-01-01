FROM python:3.13-alpine
RUN apk add --no-cache tzdata ca-certificates
WORKDIR /app
COPY reports.py audit.py app.py rates.py ui.html rechner.html ./
CMD ["python3","-B","-u","app.py"]
