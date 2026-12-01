#version 330 core

out vec4 FragColor;

uniform vec2 uResolution;
uniform float uVignetteStrength;
uniform float uDamageFlash;

void main()
{
    vec2 uv = gl_FragCoord.xy / uResolution;
    vec2 centered = (uv - 0.5) * vec2(uResolution.x / uResolution.y, 1.0);
    float distanceFromCenter = length(centered);
    float vignette = smoothstep(0.28, 0.82, distanceFromCenter) * uVignetteStrength;
    float flash = clamp(uDamageFlash, 0.0, 1.0);
    vec3 tint = mix(vec3(0.0), vec3(0.62, 0.015, 0.01), flash);
    float alpha = max(vignette, flash * 0.38);
    FragColor = vec4(tint, alpha);
}
