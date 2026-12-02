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
    vec3 albedo = albedoSample.rgb * vColor;
    float roughness = clamp(texture(uRoughnessMap, vUV).r, 0.04, 1.0);

    vec3 lightDirection = normalize(uLightDirection);
    vec3 viewDirection = normalize(uCameraPosition - vWorldPosition);
    vec3 halfDirection = normalize(lightDirection + viewDirection);
    float diffuse = max(dot(normal, lightDirection), 0.0);
    float shininess = mix(72.0, 8.0, roughness);
    float specular = pow(max(dot(normal, halfDirection), 0.0), shininess);

    vec3 pointLighting = vec3(0.0);
    for (int index = 0; index < uPointLightCount; ++index) {
        vec4 positionRadius = uPointLightPositionRadius[index];
        vec4 colorIntensity = uPointLightColorIntensity[index];
        vec3 toLight = positionRadius.xyz - vWorldPosition;
        float distanceToLight = length(toLight);
        float attenuation = max(
            0.0,
            1.0 - distanceToLight / max(positionRadius.w, 0.001)
        );
        attenuation *= attenuation;
        float pointDiffuse = max(dot(normal, normalize(toLight)), 0.0);
        pointLighting += colorIntensity.rgb * colorIntensity.a
            * attenuation * (0.25 + 0.75 * pointDiffuse);
    }

    vec3 litColor = albedo * (
        uAmbientColor + uLightColor * diffuse + pointLighting
    );
    litColor += uLightColor * specular * (1.0 - roughness) * 0.20;
    litColor += albedo * uEmissionStrength;

    vec3 fogColorLinear = pow(max(uFogColor, vec3(0.0)), vec3(2.2));
    float viewDistance = length(uCameraPosition - vWorldPosition);
    float fogAmount = 1.0 - exp(-pow(viewDistance * uFogDensity, 2.0));
    litColor = mix(litColor, fogColorLinear, clamp(fogAmount, 0.0, 1.0));
    vec3 displayColor = pow(max(litColor, vec3(0.0)), vec3(1.0 / 2.2));
    FragColor = vec4(displayColor, 1.0);
}
