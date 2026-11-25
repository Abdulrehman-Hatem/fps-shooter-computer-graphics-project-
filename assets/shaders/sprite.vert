#version 330 core

layout (location = 0) in vec2 aPosition;
layout (location = 1) in vec2 aUV;

out vec2 vUV;

uniform vec2 uScreenSize;
uniform vec2 uPosition;
uniform vec2 uSize;

void main()
{
    vec2 pixelPosition = uPosition + aPosition * uSize;
    vec2 clipPosition = vec2(
        pixelPosition.x / uScreenSize.x * 2.0 - 1.0,
        1.0 - pixelPosition.y / uScreenSize.y * 2.0
    );
    gl_Position = vec4(clipPosition, 0.0, 1.0);
    vUV = aUV;
}
