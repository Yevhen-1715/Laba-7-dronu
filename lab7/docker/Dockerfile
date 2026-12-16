FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
SHELL ["/bin/bash", "-c"]

# Gazebo Harmonic
RUN apt-get update && apt-get install -y curl gnupg ca-certificates \
 && curl -fsSL https://packages.osrfoundation.org/gazebo.gpg -o /usr/share/keyrings/gazebo.gpg \
 && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/gazebo.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable jammy main" \
    > /etc/apt/sources.list.d/gazebo-stable.list \
 && apt-get update && apt-get install -y gz-harmonic

# ArduPilot SITL: Copter 4.6.3, остання стабільна гілка з параметром WPNAV_SPEED
RUN apt-get install -y git build-essential cmake python3-pip \
 && pip3 install "empy==3.3.4" pexpect future pymavlink
RUN git clone --depth 1 -b Copter-4.6.3 --recurse-submodules --shallow-submodules \
      https://github.com/ArduPilot/ardupilot.git /opt/ardupilot \
 && cd /opt/ardupilot && ./waf configure --board sitl && ./waf copter -j4

# плагін, що з'єднує Gazebo з ArduPilot
RUN apt-get install -y libgz-sim8-dev rapidjson-dev libopencv-dev libgstreamer1.0-dev \
      libgstreamer-plugins-base1.0-dev gstreamer1.0-plugins-bad gstreamer1.0-libav gstreamer1.0-gl \
 && git clone --depth 1 https://github.com/ArduPilot/ardupilot_gazebo.git /opt/ardupilot_gazebo \
 && cd /opt/ardupilot_gazebo && mkdir build && cd build \
 && GZ_VERSION=harmonic cmake .. -DCMAKE_BUILD_TYPE=RelWithDebInfo && make -j2
ENV GZ_SIM_SYSTEM_PLUGIN_PATH=/opt/ardupilot_gazebo/build \
    GZ_SIM_RESOURCE_PATH=/opt/ardupilot_gazebo/models:/opt/ardupilot_gazebo/worlds

# QGroundControl 5.0.8 (не запускається від root, тому окремий користувач)
RUN apt-get install -y libfuse2 libxcb-cursor0 libxcb-xinerama0 libxkbcommon-x11-0 \
      libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 \
      libpulse0 libsdl2-2.0-0 libspeechd2 gstreamer1.0-plugins-good locales mesa-utils \
 && locale-gen en_US.UTF-8 && useradd -m -s /bin/bash pilot && mkdir -p /home/pilot/.config && chown pilot /home/pilot/.config \
 && curl -fL https://github.com/mavlink/qgroundcontrol/releases/download/v5.0.8/QGroundControl-x86_64.AppImage -o /tmp/qgc.AppImage \
 && chmod +x /tmp/qgc.AppImage && cd /opt && /tmp/qgc.AppImage --appimage-extract >/dev/null \
 && mv squashfs-root qgroundcontrol && chmod -R a+rX qgroundcontrol && rm /tmp/qgc.AppImage
