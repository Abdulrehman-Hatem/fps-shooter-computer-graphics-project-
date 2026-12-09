#version 330 core

layout(location = 0) in vec3 aPos;
layout(location = 1) in vec2 aUV;

// Instanced model matrix (4 vec4s)
layout(location = 2) in vec4 aModel0;
layout(location = 3) in vec4 aModel1;
layout(location = 4) in vec4 aModel2;
layout(location = 5) in vec4 aModel3;
// Instance color (r, g, b = tint/mode, a = alpha)
layout(location = 6) in vec4 aColor;

out vec2 vUV;
out vec4 vColor;

uniform mat4 uView;
uniform mat4 uProj;

void main() {
    vUV = aUV;
    vColor = aColor;

    mat4 model = mat4(aModel0, aModel1, aModel2, aModel3);
    gl_Position = uProj * uView * model * vec4(aPos, 1.0);
}