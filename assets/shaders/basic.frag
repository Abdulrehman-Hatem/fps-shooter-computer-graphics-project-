#version 330 core

in vec3 vNormal;
in vec3 vWorldPosition;

out vec4 FragColor;

uniform vec3 uCameraPosition;
uniform vec3 uObjectColor;
uniform vec3 uFogColor;
uniform float uFogDensity;
uniform float uEmissiveStrength;
uniform int uPointLightCount;
uniform vec4 uPointLightPositionRadius[8];
uniform vec4 uPointLightColorIntensity[8];

void main()
{
    if (uEmissiveStrength > 0.0) {
        FragColor = vec4(uObjectColor * uEmissiveStrength, 1.0);
        return;
    }

    // Normalize here because interpolated normals can change length.
    vec3 normal = normalize(vNormal);
    vec3 lightDirection = normalize(vec3(-0.4, 1.0, 0.7));
    float diffuse = max(dot(normal, lightDirection), 0.0);
    vec3 viewDirection = normalize(uCameraPosition - vWorldPosition);
    vec3 halfDirection = normalize(lightDirection + viewDirection);
    float specular = pow(max(dot(normal, halfDirection), 0.0), 32.0);

    vec3 litColor = uObjectColor * (0.10 + diffuse * 0.52)
        + vec3(1.0) * specular * 0.04;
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
        litColor += uObjectColor * colorIntensity.rgb
            * colorIntensity.a * attenuation * (0.25 + pointDiffuse);
    }
    float fogAmount = 1.0 - exp(-pow(length(uCameraPosition - vWorldPosition) * uFogDensity, 2.0));
    litColor = mix(litColor, uFogColor, clamp(fogAmount, 0.0, 1.0));
    FragColor = vec4(litColor, 1.0);
}
