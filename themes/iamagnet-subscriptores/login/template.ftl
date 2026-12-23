<#-- IAMagnet · armazón de todas las pantallas de acceso de los subscriptores: panel de marca y tarjeta con el formulario.
     Mantiene lo que Keycloak necesita (sondeo de sesión en otras pestañas, módulos de passkeys, mensajes y pasos alternativos). -->
<#import "marca.ftl" as marca>
<#macro registrationLayout bodyClass="" displayInfo=false displayMessage=true displayRequiredFields=false>
<#assign res="${url.resourcesPath}" v="?v=${properties.assets!'1'}" web="${properties.webUrl!''}">
<#assign esRegistro=(pageId!'')?starts_with('register')>
<!DOCTYPE html>
<html lang="${lang!'es'}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <meta name="color-scheme" content="light dark">
  <title><#if esRegistro>${msg("registerTitle")}<#else>${msg("loginTitle", "")}</#if> · IAMagnet</title>
  <link rel="icon" href="${res}/img/favicon.svg" type="image/svg+xml">
  <link rel="preload" href="${res}/fonts/manrope-latin.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="${res}/css/iamagnet.css${v}">
  <script type="importmap">{"imports":{"rfc4648":"${url.resourcesCommonPath}/vendor/rfc4648/rfc4648.js"}}</script>
  <#if scripts??><#list scripts as script><script src="${script}"></script></#list></#if>
  <script type="module" src="${res}/js/iamagnet.js${v}"></script>
  <script type="module">
    <#outputformat "JavaScript">
    import { startSessionPolling } from ${(url.resourcesPath + "/js/authChecker.js")?c};
    startSessionPolling(${url.ssoLoginInOtherTabsUrl?c});
    </#outputformat>
  </script>
  <#if authenticationSession??>
  <script type="module">
    <#outputformat "JavaScript">
    import { checkAuthSession } from ${(url.resourcesPath + "/js/authChecker.js")?c};
    checkAuthSession(${authenticationSession.authSessionIdHash?c});
    </#outputformat>
  </script>
  </#if>
</head>
<body class="${bodyClass}" data-page="${(pageId!'')?replace('.ftl','')}">
<div class="shell">
  <aside class="brand">
    <a class="logo inv" href="${web}/" aria-label="${msg('iamHome')}"><@marca.logo/></a>
    <div class="art" aria-hidden="true"><@marca.iman/></div>
    <div class="pitch">
      <p class="big"><#if esRegistro>${msg("iamAsideRegister")}<#else>${msg("iamAsideLogin")}</#if></p>
      <p class="sub">${msg("iamAsideText")}</p>
      <ul>
        <li><span class="fi"><svg viewBox="0 0 24 24"><path d="M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5"/></svg></span><span><b>${msg("iamF1")}</b>${msg("iamF1d")}</span></li>
        <li><span class="fi"><svg viewBox="0 0 24 24"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg></span><span><b>${msg("iamF2")}</b>${msg("iamF2d")}</span></li>
        <li><span class="fi"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg></span><span><b>${msg("iamF3")}</b>${msg("iamF3d")}</span></li>
      </ul>
    </div>
  </aside>
  <main>
    <div class="card">
      <p class="kick"><#if esRegistro>${msg("iamKickerRegister")}<#else>${msg("iamKickerLogin")}</#if></p>
      <h1 id="kc-page-title"><#nested "header"></h1>
      <#if auth?has_content && auth.showUsername() && !auth.showResetCredentials()>
        <#nested "show-username">
        <p class="who"><span id="kc-attempted-username">${auth.attemptedUsername}</span><a id="reset-login" href="${url.loginRestartFlowUrl}">${msg("restartLoginTooltip")}</a></p>
      </#if>
      <#-- Las acciones que inicia la propia aplicación no enseñan avisos de «tienes que completar esto» -->
      <#if displayMessage && message?has_content && (message.type != 'warning' || !isAppInitiatedAction??)>
        <div class="al alert-${message.type}" role="<#if message.type = 'error'>alert<#else>status</#if>"><span class="al-t">${kcSanitize(message.summary)?no_esc}</span></div>
      </#if>
      <#nested "form">
      <#if auth?has_content && auth.showTryAnotherWayLink()>
        <form id="kc-select-try-another-way-form" action="${url.loginAction}" method="post">
          <input type="hidden" name="tryAnotherWay" value="on">
          <button class="link" id="try-another-way" type="submit">${msg("doTryAnotherWay")}</button>
        </form>
      </#if>
      <#if switchOrganizationEnabled?? && switchOrganizationEnabled>
        <form id="kc-switch-organization-form" action="${url.loginAction}" method="post">
          <input type="hidden" name="switchOrganization" value="true">
          <button class="link" id="switch-organization" type="submit">${msg("doSwitchOrganization")}</button>
        </form>
      </#if>
      <#nested "socialProviders">
      <#if displayInfo><div class="info"><#nested "info"></div></#if>
    </div>
    <footer>
      <a href="${web}/">${msg("iamHome")}</a>
      <a href="${web}/aviso-legal.html">${msg("iamLegalNotice")}</a>
      <a href="${web}/privacidad.html">${msg("iamPrivacyShort")}</a>
      <a href="${web}/cookies.html">${msg("iamCookies")}</a>
      <a href="mailto:hola@iamagnet.es">${msg("iamHelp")}</a>
    </footer>
  </main>
</div>
</body>
</html>
</#macro>
