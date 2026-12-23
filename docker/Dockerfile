FROM scratch AS archive
ADD --checksum=sha256:dacb8264197a3f7fda6001285a5a506fc97ee943881261c2c3bd63c882f22e05 \
    https://download.blender.org/release/Blender5.3/blender-5.3.0-linux-x64.tar.xz /blender.tar.xz

FROM ubuntu:24.04 AS runtime
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates python3 xz-utils libx11-6 libxrender1 libxi6 libxfixes3 libxkbcommon0 \
    libgl1 libsm6 libxxf86vm1 libxrandr2 libxinerama1 libxcursor1 libegl1 libgomp1 \
    && rm -rf /var/lib/apt/lists/*
RUN --mount=type=bind,from=archive,source=/,target=/archive \
    mkdir /opt/blender && tar -xJf /archive/blender.tar.xz -C /opt/blender --strip-components=1 \
    && ln -s /opt/blender/blender /usr/local/bin/blender && blender --version
WORKDIR /workspace

FROM runtime AS generator
COPY src/blender2rlenv /opt/src/blender2rlenv
ENV PYTHONPATH=/opt/src
ENTRYPOINT ["python3", "-m", "blender2rlenv.cli"]
