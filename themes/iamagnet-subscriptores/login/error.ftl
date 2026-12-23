<#import "template.ftl" as layout>
<@layout.registrationLayout displayMessage=false; section>
  <#if section = "header">${msg("errorTitle")}
  <#elseif section = "form">
    <div id="kc-error-message">
      <div class="al alert-error" role="alert"><span class="al-t">${kcSanitize(message.summary)?no_esc}</span></div>
      <p class="mini">${msg("iamErrorHelp")} <a href="mailto:hola@iamagnet.es">hola@iamagnet.es</a><#if traceId??><br><span id="traceId">${msg("traceIdSupportMessage", traceId)}</span></#if></p>
      <a class="b b-p b-w" href="${properties.webUrl!''}/auth/login?realm=subscriptores">${msg("iamRetry")}</a>
      <a class="b b-s b-w" id="backToApplication" href="${properties.webUrl!''}/">${msg("backToApplication")}</a>
    </div>
  </#if>
</@layout.registrationLayout>
