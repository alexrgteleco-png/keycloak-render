<#import "template.ftl" as layout>
<#import "user-profile-commons.ftl" as perfil>
<#import "register-commons.ftl" as registerCommons>
<#import "campos.ftl" as campos>
<#import "sociales.ftl" as sociales>
<@layout.registrationLayout displayMessage=messagesPerField.exists('global') displayInfo=true; section>
  <#if section = "header"><#if messageHeader??>${kcSanitize(msg("${messageHeader}"))?no_esc}<#else>${msg("registerTitle")}</#if>
  <#elseif section = "form">
    <p class="lead">${msg("iamLeadRegister")}</p>
    <form id="kc-register-form" class="f grid" action="${url.registrationAction}" method="post" data-min="${(passwordPolicies.length)!8}">
      <h2 class="leg">${msg("iamLegAccess")}</h2>
      <@perfil.userProfileFormFields ayuda=false; callback, attribute>
        <#if callback = "afterField" && passwordRequired?? && (attribute.name == 'username' || (attribute.name == 'email' && realm.registrationEmailAsUsername))>
          <@campos.clave id="password" etiqueta=msg("password") autocompletar="new-password" error=messagesPerField.existsError('password')?then(messagesPerField.get('password'),'') requerido=true/>
          <@campos.clave id="password-confirm" etiqueta=msg("passwordConfirm") autocompletar="new-password" error=messagesPerField.existsError('password-confirm')?then(messagesPerField.get('password-confirm'),'') requerido=true/>
          <ul class="rules" id="pw-rules" hidden>
            <li data-r="min">${msg("iamPwMin", ((passwordPolicies.length)!8)?c)}</li><li data-r="mail">${msg("iamPwMail")}</li><li data-r="same">${msg("iamPwSame")}</li>
          </ul>
        </#if>
        <#if callback = "afterField" && attribute.name == 'email'><h2 class="leg">${msg("iamLegAbout")}</h2></#if>
      </@perfil.userProfileFormFields>
      <@registerCommons.termsAcceptance/>
      <#if recaptchaRequired?? && (recaptchaVisible!false)><div class="g-recaptcha" data-size="compact" data-sitekey="${recaptchaSiteKey}" data-action="${recaptchaAction}"></div></#if>
      <p class="mini priv">${msg("iamPrivacy")} <a href="${properties.webUrl!''}/privacidad.html" target="_blank" rel="noopener">${msg("iamPrivacyLink")}</a>.</p>
      <#if recaptchaRequired?? && !(recaptchaVisible!false)>
        <script>function onSubmitRecaptcha(token) { document.getElementById("kc-register-form").requestSubmit(); }</script>
        <button class="b b-p b-w g-recaptcha" data-sitekey="${recaptchaSiteKey}" data-callback="onSubmitRecaptcha" data-action="${recaptchaAction}" type="submit">${msg("doRegister")}</button>
      <#else>
        <button class="b b-p b-w" id="kc-register" type="submit">${msg("doRegister")}</button>
      </#if>
    </form>
    <script type="module" src="${url.resourcesPath}/js/passwordVisibility.js"></script>
  <#elseif section = "socialProviders"><@sociales.botones/>
  <#elseif section = "info"><p class="swap">${msg("iamHaveAccount")} <a href="${url.loginUrl}">${msg("iamDoLogin")}</a></p>
  </#if>
</@layout.registrationLayout>
