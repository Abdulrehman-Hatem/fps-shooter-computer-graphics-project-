#version 330 core

in vec3 vWorldPosition;
in vec3 vNormal;
in vec2 vUV;
in vec3 vTangent;
in vec3 vBitangent;
in vec3 vColor;

out vec4 FragColor;

uniform sampler2D uAlbedoMap;
uniform sampler2D uNormalMap;
uniform sampler2D uRoughnessMap;
uniform vec3 uCameraPosition;
uniform vec3 uFogColor;
uniform vec3 uLightDirection;
uniform vec3 uLightColor;
uniform vec3 uAmbientColor;
uniform float uFogDensity;
uniform float uEmissionStrength;
uniform int uPointLightCount;
uniform vec4 uPointLightPositionRadius[8];
uniform vec4 uPointLightColorIntensity[8];

// 4x4 ordered Bayer dithering matrix in [-0.5, 0.5]
float bayer4x4(vec2 screenPos)
{
    ivec2 p = ivec2(mod(screenPos, 4.0));
    int index = p.y * 4 + p.x;
    const float table[16] = float[16](
         0.0,  8.0,  2.0, 10.0,
        12.0,  4.0, 14.0,  6.0,
         3.0, 11.0,  1.0,  9.0,
        15.0,  7.0, 13.0,  5.0
    );
    return (table[index] / 16.0) - 0.5;
}

void main()
{
    vec3 geometricNormal = normalize(vNormal);
    vec3 tangent = normalize(vTangent - geometricNormal * dot(vTangent, geometricNormal));
    vec3 bitangent = normalize(cross(geometricNormal, tangent));
    if (dot(bitangent, vBitangent) < 0.0) {
        bitangent = -bitangent;
    }

    vec3 tangentNormal = texture(uNormalMap, vUV).xyz * 2.0 - 1.0;
    vec3 normal = normalize(mat3(tangent, bitangent, geometricNormal) * tangentNormal);
    vec4 albedoSample = texture(uAlbedoMap, vUV);
    if (albedoSample.a < 0.5) {
        discard;
    }

    // High-contrast brutalist albedo curve
    vec3 rawAlbedo = albedoSample.rgb * vColor;
    vec3 albedo = clamp(pow(rawAlbedo, vec3(1.12)) * 1.14, 0.0, 1.0);
    float roughness = clamp(texture(uRoughnessMap, vUV).r, 0.04, 1.0);

    float dither = bayer4x4(gl_FragCoord.xy);

    vec3 lightDirection = normalize(uLightDirection);
    vec3 viewDirection = normalize(uCameraPosition - vWorldPosition);
    vec3 halfDirection = normalize(lightDirection + viewDirection);

    // Quantized cel-dithered directional diffuse (5 brutalist tonal steps)
    float rawDiffuse = max(dot(normal, lightDirection), 0.0);
    float quantizedDiffuse = clamp(floor((rawDiffuse + dither * 0.14) * 4.5) / 4.5, 0.0, 1.0);

    float shininess = mix(84.0, 10.0, roughness);
    float rawSpec = pow(max(dot(normal, halfDirection), 0.0), shininess);
    float specular = smoothstep(0.32, 0.48, rawSpec + dither * 0.08);

    // Point lights with ordered Bayer dithered falloff rings
    vec3 pointLighting = vec3(0.0);
    for (int index = 0; index < uPointLightCount; ++index) {
        vec4 positionRadius = uPointLightPositionRadius[index];
        vec4 colorIntensity = uPointLightColorIntensity[index];
        vec3 toLight = positionRadius.xyz - vWorldPosition;
        float distanceToLight = length(toLight);
        float normDist = distanceToLight / max(positionRadius.w, 0.001);
        float attenuation = max(0.0, 1.0 - normDist);
        attenuation *= attenuation;
        // Quantize point light rings slightly with Bayer dither for retro-industrial look
        float bandedAtten = max(0.0, floor((attenuation + dither * 0.07) * 6.0) / 6.0);
        float pointDiffuse = max(dot(normal, normalize(toLight)), 0.0);
        pointLighting += colorIntensity.rgb * colorIntensity.a
            * mix(attenuation, bandedAtten, 0.65) * (0.28 + 0.72 * pointDiffuse);
    }

    // Architectural grid/cavity ink accents along 1m/2m world seams and normal discontinuities
    vec3 worldFract = abs(fract(vWorldPosition + 0.5) - 0.5);
    vec3 fw = max(fwidth(vWorldPosition), vec3(0.001));
    vec3 gridDist = worldFract / fw;
    float minGrid = min(min(gridDist.x, gridDist.y), gridDist.z);
    float seamInk = smoothstep(0.65, 1.65, minGrid);
    float normalEdge = clamp(length(fwidth(geometricNormal)) * 1.6, 0.0, 1.0);
    float brutalistOutline = mix(1.0, 0.35, normalEdge) * mix(0.76, 1.0, seamInk);

    vec3 litColor = albedo * (
        uAmbientColor * 1.15 + uLightColor * quantizedDiffuse + pointLighting
    ) * brutalistOutline;
    litColor += uLightColor * specular * (1.0 - roughness) * 0.32;
    litColor += albedo * uEmissionStrength * 1.35;

    // Dithered atmospheric fog transition
    vec3 fogColorLinear = pow(max(uFogColor, vec3(0.0)), vec3(2.2));
    float viewDistance = length(uCameraPosition - vWorldPosition);
    float fogAmount = 1.0 - exp(-pow(viewDistance * uFogDensity, 2.0));
    float ditheredFog = clamp(fogAmount + dither * 0.045, 0.0, 1.0);
    litColor = mix(litColor, fogColorLinear, ditheredFog);

    vec3 displayColor = pow(max(litColor, vec3(0.0)), vec3(1.0 / 2.2));
    FragColor = vec4(displayColor, 1.0);
}
