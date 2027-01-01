FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
# PyTorch's own index has a CPU-only build (2.16.0+cpu, which pip prefers); the one on PyPI brings several GB of GPU libraries.
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
COPY listening listening
COPY reader reader
COPY static static
# The volumes take these directories' owner on first use, so nobody can write to them.
RUN mkdir /data /models && chown nobody /data /models
ENV HF_HOME=/models/home
# ONNX Runtime (text recognition) and Hugging Face (model downloads) report usage unless told not to.
ENV ORT_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_TELEMETRY=1
USER nobody
EXPOSE 8000
CMD ["uvicorn", "reader.main:from_env", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
