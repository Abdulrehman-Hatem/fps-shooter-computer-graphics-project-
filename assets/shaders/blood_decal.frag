#version 330 core

in vec2 vUV;
in float vAlpha;

out vec4 FragColor;

uniform sampler2D uDecalTexture;

void main() {
    // Simple circular blood splatter with soft edges
    vec2 centered = vUV - vec2(0.5);
    float dist = length(centered) * 2.0;
    
    // Soft circular falloff
    float alpha = smoothstep(1.0, 0.0, dist);
    
    // Add some noise for organic look
    float noise = fract(sin(dot(vUV * 50.0, vec2(12.9898, 78.233))) * 43758.5453);
    alpha *= (0.7 + 0.3 * noise);
    
    // Dark red blood color
    vec3 bloodColor = vec3(0.35, 0.02, 0.01);
    
    float finalAlpha = vAlpha * alpha;
    FragColor = vec4(bloodColor, finalAlpha);
}