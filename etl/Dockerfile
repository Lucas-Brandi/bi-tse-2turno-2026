FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Dependências Python (versões fixadas em requirements.txt)
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# O código do pacote etl/ é montado como volume em /app/etl no compose.
# Em build standalone, descomente a linha abaixo:
# COPY etl /app/etl

CMD ["python", "-m", "etl.load"]
