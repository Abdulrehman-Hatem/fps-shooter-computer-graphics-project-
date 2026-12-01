#version 330 core

in vec2 vUV;
in vec3 vWorldPosition;

out vec4 FragColor;

uniform sampler2D uTexture;
uniform vec4 uTint;
uniform vec3 uCameraPosition;
uniform vec3 uFogColor;
uniform float uFogDensity;

void main()
{
    vec4 color = texture(uTexture, vUV) * uTint;
    float fogAmount = 1.0 - exp(-pow(length(uCameraPosition - vWorldPosition) * uFogDensity, 2.0));
    color.rgb = mix(color.rgb, uFogColor, clamp(fogAmount, 0.0, 1.0));
    FragColor = color;
}
