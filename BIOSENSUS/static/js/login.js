/* =========================================================
   BIOSENSUS | Login
   Etapa 1: ID da fazenda + senha
   Etapa 2: nome da propriedade + como quer ser chamado
========================================================= */

// Para onde ir depois de concluir o login.
const DESTINO = "/";

const CHAVE_LEMBRAR = "biosensus_id_fazenda";

/** POST JSON para a API. Devolve { ok, status, dados }; lança erro só se não houver rede. */
async function chamar(url, corpo) {
    const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(corpo)
    });
    let dados = null;
    try { dados = await res.json(); } catch (e) {}
    return { ok: res.ok, status: res.status, dados };
}

const welcome = document.getElementById("welcome");
const loginForm = document.getElementById("loginForm");
const profileForm = document.getElementById("profileForm");
const idInput = document.getElementById("id_fazenda");
const passwordInput = document.getElementById("password");
const togglePassword = document.getElementById("togglePassword");
const rememberInput = document.getElementById("remember");
const statusMessage = document.getElementById("statusMessage");
const forgotPassword = document.getElementById("forgotPassword");
const farmNameInput = document.getElementById("farmName");
const userNameInput = document.getElementById("userName");
const profileMessage = document.getElementById("profileMessage");
const backToLogin = document.getElementById("backToLogin");
const welcomeTitle = welcome.querySelector("h2");
const welcomeText = welcome.querySelector("p");

const TEXTO_LOGIN = {
    titulo: welcomeTitle.textContent,
    html: welcomeText.innerHTML
};

let fazendaLogada = null; // { id, nome }

try {
    const salvo = localStorage.getItem(CHAVE_LEMBRAR);
    if (salvo) {
        idInput.value = salvo;
        rememberInput.checked = true;
    }
} catch (e) {}

/* ---------- Mostrar / ocultar senha ---------- */
togglePassword.addEventListener("click", () => {
    const mostrando = passwordInput.type === "text";

    passwordInput.type = mostrando ? "password" : "text";
    togglePassword.textContent = mostrando ? "Mostrar" : "Ocultar";
    togglePassword.setAttribute("aria-label", mostrando ? "Mostrar senha" : "Ocultar senha");
    togglePassword.setAttribute("aria-pressed", String(!mostrando));
});

/* ---------- Etapa 1: login ---------- */
loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const id = idInput.value.trim().toUpperCase();
    const password = passwordInput.value;
    const botao = loginForm.querySelector(".login-button");

    if (!id || !password) {
        statusMessage.textContent = "Preencha os campos para continuar.";
        return;
    }

    statusMessage.textContent = "Conectando ao sistema...";
    botao.disabled = true;

    let r;
    try {
        r = await chamar("/api/login", { id_fazenda: id, senha: password });
    } catch (e) {
        botao.disabled = false;
        statusMessage.textContent = "Não foi possível conectar. Verifique a internet e tente de novo.";
        return;
    }
    botao.disabled = false;

    if (!r.ok) {
        passwordInput.value = "";
        passwordInput.focus();
        statusMessage.textContent = (r.dados && r.dados.erro) || "Não foi possível entrar. Tente novamente.";
        return;
    }
    const resultado = r.dados;

    try {
        if (rememberInput.checked) localStorage.setItem(CHAVE_LEMBRAR, id);
        else localStorage.removeItem(CHAVE_LEMBRAR);
    } catch (e) {}

    fazendaLogada = { id, nome: resultado.fazenda || "", usuario: resultado.nome || "" };
    statusMessage.textContent = "";
    mostrarPerfil();
});

forgotPassword.addEventListener("click", (event) => {
    event.preventDefault();

    statusMessage.textContent =
        "Peça uma nova senha ao administrador da sua fazenda.";
});

/* ---------- Etapa 2: propriedade + nome ---------- */
function mostrarPerfil() {
    welcomeTitle.textContent = "Quase lá!";
    welcomeText.innerHTML = "Confirme sua propriedade e como<br>gostaria de ser chamado.";

    loginForm.hidden = true;
    profileForm.hidden = false;
    farmNameInput.value = fazendaLogada.nome;
    userNameInput.value = fazendaLogada.usuario;
    userNameInput.focus();
}

function voltarLogin() {
    // a sessão já foi aberta na etapa 1: voltar = sair
    fetch("/logout", { method: "POST", redirect: "manual" }).catch(() => {});
    welcomeTitle.textContent = TEXTO_LOGIN.titulo;
    welcomeText.innerHTML = TEXTO_LOGIN.html;

    profileForm.hidden = true;
    loginForm.hidden = false;
    profileMessage.textContent = "";
    passwordInput.value = "";
    passwordInput.focus();
}

backToLogin.addEventListener("click", (event) => {
    event.preventDefault();
    voltarLogin();
});

profileForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const propriedade = farmNameInput.value;   // somente leitura: vem do ID da fazenda
    const nome = userNameInput.value.replace(/\s+/g, " ").trim();
    const botao = profileForm.querySelector(".login-button");

    if (nome.length < 2) {
        profileMessage.textContent = "Informe como gostaria de ser chamado (mínimo 2 letras).";
        userNameInput.focus();
        return;
    }

    profileMessage.textContent = "Salvando...";
    botao.disabled = true;
    let r;
    try {
        r = await chamar("/api/perfil", { nome: nome });
    } catch (e) {
        botao.disabled = false;
        profileMessage.textContent = "Não foi possível conectar. Tente novamente.";
        return;
    }
    if (r.status === 401) { location.replace("/login"); return; }
    botao.disabled = false;
    if (!r.ok) {
        const det = r.dados && r.dados.detalhes;
        profileMessage.textContent = (det && Object.values(det)[0]) || (r.dados && r.dados.erro) || "Não foi possível salvar.";
        return;
    }

    profileMessage.textContent = `Olá, ${nome}! Abrindo ${propriedade}...`;
    setTimeout(() => location.replace(DESTINO), 600);
});
