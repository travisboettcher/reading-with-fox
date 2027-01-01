# The app's voice: Jane, from Pocket TTS.
FROM python:3.11-slim
WORKDIR /srv
# From PyTorch's own index, because the build on PyPI brings several GB of GPU libraries.
RUN pip install --no-cache-dir torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py times.py ./
RUN mkdir /models && chown nobody /models
ENV HF_HOME=/models/home TORCH_HOME=/models/torch XDG_CACHE_HOME=/models/cache HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
USER nobody
EXPOSE 8880
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8880"]
