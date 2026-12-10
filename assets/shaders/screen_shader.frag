#version 330 core

out vec4 FragColor;

uniform sampler2D uSceneTexture;
uniform vec2 uResolution;
uniform float uTime;
uniform int uShaderMode; // 0=NONE, 1=CRT, 2=CRT_FLAT, 3=PSX, 4=VHS, 5=NOIR, 6=AMBER
uniform float uBrightness; // 0.50..1.80 (1.0 = neutral)

vec3 applyBrightness(vec3 col)
{
    float b = clamp(uBrightness, 0.45, 2.0);
    if (abs(b - 1.0) < 0.001) {
        return col;
    }
    vec3 lifted = pow(max(col, vec3(0.0)), vec3(1.0 / b));
    return clamp(lifted * (0.85 + 0.15 * b), 0.0, 1.0);
}

float hash12(vec2 p)
{
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float bayer4x4(vec2 fragCoord)
{
    int x = int(mod(fragCoord.x, 4.0));
    int y = int(mod(fragCoord.y, 4.0));
    int idx = y * 4 + x;
    const float m[16] = float[16](
         0.0,  8.0,  2.0, 10.0,
        12.0,  4.0, 14.0,  6.0,
         3.0, 11.0,  1.0,  9.0,
        15.0,  7.0, 13.0,  5.0
    );
    return (m[idx] + 0.5) / 16.0 - 0.5;
}

vec2 barrelDistort(vec2 uv, float amount)
{
    vec2 cc = uv * 2.0 - 1.0;
    float r2 = dot(cc, cc);
    cc *= 1.0 + amount * r2;
    return cc * 0.5 + 0.5;
}

vec3 applyCrtPhosphor(vec2 sampleUv, bool withBezel)
{
    vec2 fromCenter = sampleUv - 0.5;
    float ca = 0.0016 * (0.4 + 1.6 * dot(fromCenter, fromCenter));
    float r = texture(uSceneTexture, clamp(sampleUv + vec2(ca, 0.0), 0.0, 1.0)).r;
    float g = texture(uSceneTexture, sampleUv).g;
    float b = texture(uSceneTexture, clamp(sampleUv - vec2(ca, 0.0), 0.0, 1.0)).b;
    vec3 col = vec3(r, g, b);

    // Subtle phosphor bloom lift from horizontal neighbors
    vec2 px = 1.0 / max(uResolution, vec2(1.0));
    vec3 blur = 0.5 * (
        texture(uSceneTexture, clamp(sampleUv + vec2(px.x * 1.5, 0.0), 0.0, 1.0)).rgb +
        texture(uSceneTexture, clamp(sampleUv - vec2(px.x * 1.5, 0.0), 0.0, 1.0)).rgb
    );
    col = mix(col, max(col, blur * 1.08), 0.28);

    // Crisp horizontal scanlines
    float scanCount = min(uResolution.y * 0.5, 360.0);
    float scan = 0.86 + 0.14 * sin(sampleUv.y * scanCount * 6.2831853);
    col *= scan;

    // Subtle RGB aperture grille mask
    int subpx = int(mod(gl_FragCoord.x, 3.0));
    vec3 mask = (subpx == 0) ? vec3(1.06, 0.94, 0.94)
              : (subpx == 1) ? vec3(0.94, 1.06, 0.94)
                             : vec3(0.94, 0.94, 1.06);
    col *= mask;

    if (withBezel) {
        vec2 edge = abs(sampleUv * 2.0 - 1.0);
        float bezel = smoothstep(1.0, 0.94, max(edge.x, edge.y));
        float vig = 1.0 - 0.24 * dot(fromCenter * 1.35, fromCenter * 1.35);
        col *= bezel * clamp(vig, 0.55, 1.0);
    } else {
        float vig = 1.0 - 0.14 * dot(fromCenter * 1.25, fromCenter * 1.25);
        col *= clamp(vig, 0.78, 1.0);
    }

    col = pow(max(col, vec3(0.0)), vec3(0.96)) * 1.07;
    return clamp(col, 0.0, 1.0);
}

void main()
{
    vec2 uv = gl_FragCoord.xy / max(uResolution, vec2(1.0));

    // Mode 0: NONE
    if (uShaderMode == 0) {
        FragColor = vec4(applyBrightness(texture(uSceneTexture, uv).rgb), 1.0);
        return;
    }

    // Mode 1: CRT (curved arcade monitor + bezel)
    if (uShaderMode == 1) {
        vec2 cuv = barrelDistort(uv, 0.085);
        if (cuv.x < 0.0 || cuv.x > 1.0 || cuv.y < 0.0 || cuv.y > 1.0) {
            FragColor = vec4(0.01, 0.01, 0.012, 1.0);
            return;
        }
        FragColor = vec4(applyBrightness(applyCrtPhosphor(cuv, true)), 1.0);
        return;
    }

    // Mode 2: CRT FLAT (scanlines + RGB phosphor grille + bloom, zero curvature/bezel)
    if (uShaderMode == 2) {
        FragColor = vec4(applyBrightness(applyCrtPhosphor(uv, false)), 1.0);
        return;
    }

    // Mode 3: PSX (low-res pixel quantization + 5-bit RGB Bayer ordered dithering)
    if (uShaderMode == 3) {
        float aspect = uResolution.x / max(uResolution.y, 1.0);
        vec2 grid = vec2(floor(270.0 * aspect), 270.0);
        vec2 puv = (floor(uv * grid) + 0.5) / grid;
        vec3 col = applyBrightness(texture(uSceneTexture, puv).rgb);
        float dither = bayer4x4(floor(uv * grid)) / 24.0;
        col = floor(clamp(col + dither, 0.0, 1.0) * 24.0 + 0.5) / 24.0;
        FragColor = vec4(col, 1.0);
        return;
    }

    // Mode 4: VHS (analog tape tracking jitter, chroma bleed, grain)
    if (uShaderMode == 4) {
        float band = sin(uv.y * 16.0 - uTime * 3.2);
        float jitter = (hash12(vec2(floor(uv.y * 180.0), floor(uTime * 18.0))) - 0.5) * 0.0022;
        float tracking = smoothstep(0.96, 1.0, sin(uv.y * 4.5 + uTime * 1.7)) * 0.006;
        vec2 vuv = clamp(vec2(uv.x + jitter + tracking + band * 0.0005, uv.y), 0.001, 0.999);

        float r = texture(uSceneTexture, clamp(vuv + vec2(0.0032, 0.0), 0.0, 1.0)).r;
        float g = texture(uSceneTexture, vuv).g;
        float b = texture(uSceneTexture, clamp(vuv - vec2(0.0032, 0.001), 0.0, 1.0)).b;
        vec3 col = vec3(r, g, b);

        float scan = 0.92 + 0.08 * sin(gl_FragCoord.y * 1.5);
        float grain = (hash12(gl_FragCoord.xy + fract(uTime) * 250.0) - 0.5) * 0.085;
        col = col * scan + grain;
        col *= vec3(1.04, 0.98, 1.03);
        vec2 fc = uv - 0.5;
        col *= clamp(1.0 - 0.30 * dot(fc * 1.35, fc * 1.35), 0.5, 1.0);
        FragColor = vec4(applyBrightness(clamp(col, 0.0, 1.0)), 1.0);
        return;
    }

    // Mode 5: NOIR (high-contrast monochrome + selective vivid blood-crimson)
    if (uShaderMode == 5) {
        vec3 col = applyBrightness(texture(uSceneTexture, uv).rgb);
        float lum = dot(col, vec3(0.299, 0.587, 0.114));
        float mono = smoothstep(0.04, 0.94, lum);
        mono = pow(mono, 1.08);
        vec3 bw = vec3(mono) * vec3(0.96, 0.95, 0.92);

        float redness = col.r - max(col.g, col.b);
        float redMask = smoothstep(0.14, 0.34, redness);
        vec3 bloodCol = vec3(min(1.0, col.r * 1.25), col.g * 0.45, col.b * 0.42);
        vec3 outCol = mix(bw, bloodCol, redMask);

        float grain = (hash12(gl_FragCoord.xy + fract(uTime) * 90.0) - 0.5) * 0.045;
        vec2 fc = uv - 0.5;
        float vig = clamp(1.0 - 0.36 * dot(fc * 1.4, fc * 1.4), 0.45, 1.0);
        FragColor = vec4(clamp((outCol + grain) * vig, 0.0, 1.0), 1.0);
        return;
    }

    // Mode 6: AMBER (retro amber-phosphor tactical monitor)
    vec3 src = applyBrightness(texture(uSceneTexture, uv).rgb);
    float lum = dot(src, vec3(0.30, 0.59, 0.11));
    lum = pow(clamp(lum * 1.15, 0.0, 1.0), 0.92);
    float scan = 0.86 + 0.14 * sin(uv.y * min(uResolution.y * 0.5, 360.0) * 6.2831853);
    vec3 amber = vec3(1.05, 0.66, 0.16) * lum * scan;
    vec2 fc = uv - 0.5;
    float vig = clamp(1.0 - 0.30 * dot(fc * 1.35, fc * 1.35), 0.55, 1.0);
    FragColor = vec4(clamp(amber * vig, 0.0, 1.0), 1.0);
}
