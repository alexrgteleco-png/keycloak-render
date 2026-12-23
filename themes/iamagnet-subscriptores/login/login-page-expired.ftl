<#import "template.ftl" as layout>
<@layout.registrationLayout displayMessage=false; section>
  <#if section = "header">${msg("pageExpiredTitle")}
  <#elseif section = "form">
    <p class="lead">${msg("iamExpiredText")}</p>
    <a class="b b-p b-w" id="loginContinueLink" href="${url.loginAction}">${msg("iamExpiredContinue")}</a>
    <a class="b b-s b-w" id="loginRestartLink" href="${url.loginRestartFlowUrl}">${msg("iamExpiredRestart")}</a>
  </#if>
</@layout.registrationLayout>
