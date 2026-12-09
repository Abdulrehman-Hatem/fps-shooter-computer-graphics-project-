#version 330 core

in vec2 vUV;
in vec4 vColor;

out vec4 FragColor;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main() {
    vec2 centered = (vUV - vec2(0.5)) * 2.0;
    float dist = length(centered);
    float angle = atan(centered.y, centered.x);

    // Multi-lobe organic splatter silhouette (sharp graphic brutalist edges, not a fuzzy dot)
    float lobe1 = sin(angle * 5.0 + 0.7) * 0.16;
    float lobe2 = cos(angle * 9.0 - 1.3) * 0.10;
    float spike = pow(max(0.0, sin(angle * 7.0 + 2.1)), 4.0) * 0.24;
    float edgeRadius = 0.58 + lobe1 + lobe2 + spike;

    // Satellite micro-droplets around the main splatter
    vec2 cell = floor(vUV * 12.0);
    float cellRand = hash21(cell);
    vec2 cellLocal = fract(vUV * 12.0) - 0.5;
    float dropDist = length(cellLocal) * 2.0;
    float satellite = (cellRand > 0.74 && dist < 0.96)
        ? smoothstep(0.55, 0.35, dropDist)
        : 0.0;

    float mainMask = smoothstep(edgeRadius + 0.06, edgeRadius - 0.04, dist);
    float shape = max(mainMask, satellite);
    if (shape <= 0.02) {
        discard;
    }

    // Dark clot ink border + glossy wet arterial core
    float coreMask = smoothstep(edgeRadius * 0.72, edgeRadius * 0.15, dist);
    vec3 darkClot = vColor.rgb * 0.22;
    vec3 wetCore = vColor.rgb * 1.35;
    vec3 finalColor = mix(darkClot, wetCore, coreMask);

    // Extra bright arterial/spark highlight on headshot splatters (when green/blue > 0.10)
    if (vColor.g > 0.10) {
        float hotCenter = smoothstep(0.32, 0.0, dist);
        finalColor += vec3(0.95, 0.35, 0.12) * hotCenter * 0.65;
    }

    float finalAlpha = clamp(vColor.a * shape, 0.0, 0.95);
    FragColor = vec4(finalColor, finalAlpha);
}