<#import "template.ftl" as layout>
<#import "passkeys.ftl" as passkeys>
<#import "campos.ftl" as campos>
<#import "sociales.ftl" as sociales>
<#assign fallo=messagesPerField.existsError('username','password')>
<@layout.registrationLayout displayMessage=!fallo displayInfo=realm.password && realm.registrationAllowed && !registrationDisabled??; section>
  <#if section = "header">${msg("loginAccountTitle")}
  <#elseif section = "form">
    <#if realm.password>
    <p class="lead">${msg("iamLeadLogin")}</p>
    <#if fallo><div class="al alert-error" role="alert" id="input-error"><span class="al-t">${kcSanitize(messagesPerField.getFirstError('username','password'))?no_esc}</span></div></#if>
    <form id="kc-form-login" class="f" action="${url.loginAction}" method="post">
      <#if !usernameHidden??>
      <div class="g">
        <label class="l" for="username"><#if realm.registrationEmailAsUsername>${msg("email")}<#else>${msg("usernameOrEmail")}</#if></label>
        <input class="i" id="username" name="username" type="<#if realm.registrationEmailAsUsername>email<#else>text</#if>" value="${(login.username!'')}" required <#if !fallo>autofocus</#if> dir="ltr" autocapitalize="none" spellcheck="false" autocomplete="${(enableWebAuthnConditionalUI?has_content)?then('username webauthn', 'username')}" <#if fallo>aria-invalid="true" aria-describedby="input-error"</#if>>
      </div>
      </#if>
      <@campos.clave id="password" etiqueta=msg("password") autocompletar="current-password" requerido=false foco=fallo/>
      <div class="row">
        <#if realm.rememberMe && !usernameHidden??>
        <label class="chk"><input id="rememberMe" name="rememberMe" type="checkbox" <#if login.rememberMe??>checked</#if>> ${msg("rememberMe")}</label>
        </#if>
        <#if realm.resetPasswordAllowed><a href="${url.loginResetCredentialsUrl}">${msg("doForgotPassword")}</a></#if>
      </div>
      <input type="hidden" id="id-hidden-input" name="credentialId" <#if auth.selectedCredential?has_content>value="${auth.selectedCredential}"</#if>>
      <button class="b b-p b-w" name="login" id="kc-login" type="submit">${msg("doLogIn")}</button>
    </form>
    <@passkeys.conditionalUIData/>
    </#if>
    <script type="module" src="${url.resourcesPath}/js/passwordVisibility.js"></script>
  <#elseif section = "socialProviders"><@sociales.botones/>
  <#elseif section = "info">
    <#if !realm.resetPasswordAllowed><p class="mini">${msg("iamNoReset")} <a href="mailto:hola@iamagnet.es">hola@iamagnet.es</a></p></#if>
    <#if realm.password && realm.registrationAllowed && !registrationDisabled??><p class="swap">${msg("noAccount")} <a href="${url.registrationUrl}">${msg("doRegister")}</a></p></#if>
  </#if>
</@layout.registrationLayout>
