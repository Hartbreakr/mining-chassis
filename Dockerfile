FROM python:3.11-slim
WORKDIR /srv
COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir .
ENV CHASSIS_HOST=0.0.0.0 CHASSIS_PORT=8765 CHASSIS_DATA_DIR=/data
VOLUME /data
EXPOSE 8765
CMD ["mining-chassis"]
