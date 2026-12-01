#version 330 core

in vec3 vNormal;
in vec3 vWorldPosition;

out vec4 FragColor;

uniform vec3 uCameraPosition;
uniform vec3 uObjectColor;
uniform vec3 uFogColor;
uniform float uFogDensity;

void main()
{
    // Normalize here because interpolated normals can change length.
    vec3 normal = normalize(vNormal);
    vec3 lightDirection = normalize(vec3(-0.4, 1.0, 0.7));
    float diffuse = max(dot(normal, lightDirection), 0.0);
    vec3 viewDirection = normalize(uCameraPosition - vWorldPosition);
    vec3 halfDirection = normalize(lightDirection + viewDirection);
    float specular = pow(max(dot(normal, halfDirection), 0.0), 32.0);

    vec3 ambient = uObjectColor * 0.28;
    vec3 litColor = ambient + uObjectColor * diffuse * 0.72 + vec3(1.0) * specular * 0.08;
    float fogAmount = 1.0 - exp(-pow(length(uCameraPosition - vWorldPosition) * uFogDensity, 2.0));
    litColor = mix(litColor, uFogColor, clamp(fogAmount, 0.0, 1.0));
    FragColor = vec4(litColor, 1.0);
}
