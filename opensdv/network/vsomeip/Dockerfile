FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    cmake build-essential git ca-certificates \
    libboost-system-dev libboost-thread-dev libboost-log-dev \
    libboost-filesystem-dev libboost-serialization-dev && \
    rm -rf /var/lib/apt/lists/*
WORKDIR /build
RUN git clone --depth=1 https://github.com/COVESA/vsomeip.git
WORKDIR /build/vsomeip
RUN cmake -DCMAKE_BUILD_TYPE=Release \
          -DENABLE_SIGNAL_HANDLING=1 \
          -DDIAGNOSIS_ADDRESS=0x01 \
          -Bbuild_dir && \
    cmake --build build_dir -j"$(nproc)" && \
    # Install library so routingmanagerd can find it at runtime
    cmake --install build_dir --prefix /usr/local && \
    # cmake install may not include the daemon binary; copy it explicitly
    install -m 755 build_dir/examples/routingmanagerd/routingmanagerd /usr/local/bin/routingmanagerd && \
    ldconfig
ENTRYPOINT ["routingmanagerd"]
