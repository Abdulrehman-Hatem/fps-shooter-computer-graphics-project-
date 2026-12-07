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

    // Subtle horizontal CRT scanline micro-texture at periphery
    float scanline = sin(gl_FragCoord.y * 1.5707963) * 0.5 + 0.5;
    float edgeMask = smoothstep(0.24, 0.84, distanceFromCenter);
    float vignette = edgeMask * uVignetteStrength * (0.92 + 0.16 * scanline);

    float flash = clamp(uDamageFlash, 0.0, 1.0);
    // Deep blood-crimson peripheral pulse on damage + subtle dark iron vignette frame
    vec3 baseTint = vec3(0.02, 0.005, 0.008);
    vec3 damageTint = vec3(0.78, 0.02, 0.015);
    vec3 tint = mix(baseTint, damageTint, flash);
    float alpha = max(vignette, flash * (0.28 + 0.25 * edgeMask));
    FragColor = vec4(tint, clamp(alpha, 0.0, 0.88));
}
