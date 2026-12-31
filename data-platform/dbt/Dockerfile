FROM python:3.12-slim

WORKDIR /usr/app/dbt

RUN pip install --no-cache-dir "dbt-postgres>=1.8.0,<2.0.0"

COPY . /usr/app/dbt

ENV DBT_PROFILES_DIR=/usr/app/dbt
CMD ["dbt", "build"]
