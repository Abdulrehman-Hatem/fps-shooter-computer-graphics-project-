#version 330 core

in vec2 vUV;
in vec3 vWorldPosition;

out vec4 FragColor;

uniform sampler2D uTexture;
uniform vec4 uTint;
uniform vec3 uCameraPosition;
uniform vec3 uFogColor;
uniform float uFogDensity;
uniform int uPointLightCount;
uniform vec4 uPointLightPositionRadius[8];
uniform vec4 uPointLightColorIntensity[8];

void main()
{
    vec4 color = texture(uTexture, vUV) * uTint;
    color.rgb *= 0.58;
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
        color.rgb += colorIntensity.rgb * colorIntensity.a * attenuation;
    }
    float fogAmount = 1.0 - exp(-pow(length(uCameraPosition - vWorldPosition) * uFogDensity, 2.0));
    color.rgb = mix(color.rgb, uFogColor, clamp(fogAmount, 0.0, 1.0));
    FragColor = color;
}
