#version 330 core

in vec2 vUV;

uniform float uOpacity;

out vec4 FragColor;

void main()
{
    float radius = length((vUV - vec2(0.5)) * 2.0);
    float alpha = (1.0 - smoothstep(0.18, 1.0, radius)) * uOpacity;
    FragColor = vec4(0.008, 0.010, 0.018, alpha);
}
