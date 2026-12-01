#version 330 core

layout (location = 0) in vec3 aPosition;
layout (location = 1) in vec3 aNormal;
layout (location = 2) in vec2 aUV;
layout (location = 3) in vec3 aTangent;
layout (location = 4) in vec3 aBitangent;
layout (location = 5) in vec3 aColor;

out vec3 vWorldPosition;
out vec3 vNormal;
out vec2 vUV;
out vec3 vTangent;
out vec3 vBitangent;
out vec3 vColor;

uniform mat4 uView;
uniform mat4 uProjection;

void main()
{
    vWorldPosition = aPosition;
    vNormal = aNormal;
    vUV = aUV;
    vTangent = aTangent;
    vBitangent = aBitangent;
    vColor = aColor;
    gl_Position = uProjection * uView * vec4(aPosition, 1.0);
}
