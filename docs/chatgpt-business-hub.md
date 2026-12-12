# Ficha del negocio en ChatGPT (Business Hub)

Paso 11 del alta de una web. Da de alta el negocio en `chatgpt.com/business-hub`, para que ChatGPT lo muestre como
negocio verificado. Lo hace la persona, con la cuenta de ChatGPT del negocio; el sistema solo guía y comprueba.

Comprobado el 12-12-2026 con DesarrolloMCP (autónomo en España).

## Qué puede preparar el sistema y qué no

- **Sí:** nombre, categoría, descripción (unos 300 caracteres como máximo), tres fotos de 600 × 600 (JPG o PNG), la
  política de devoluciones tal como está en la web, y el registro TXT del dominio si tiene acceso al DNS.
- **No:** teclear códigos de verificación, escribir los datos fiscales ni subir documentos. Los documentos nunca se
  piden por chat ni por correo.

## Pasos

1. **Crear la ficha.** Tipo «a través de un sitio web» si no hay local. La categoría se elige de una lista cerrada (no
   hay «curso» ni «academia»; ChatGPT puede proponer otra después).
2. **Verificar el dominio.** Registro TXT `openai-business-profile.<dominio>` con el valor que da la pantalla. El alta
   lo detecta sola.
3. **Verificar el correo de contacto.** Llega un código de 6 cifras; lo teclea la persona.
4. **Verificar el negocio** (botón «Verificar»). Pide dos cosas que tienen que coincidir entre sí:
   - *Business Details*: tipo y número de registro, y dirección.
   - *Business document*: un documento oficial con el nombre legal y el número fiscal.
5. **Publicar** la ficha cuando OpenAI apruebe la revisión, y apuntarlo:
   `hseo config <web> presencia.chatgpt publicada` (mientras revisan: `… presencia.chatgpt revision`).

## Verificación del negocio: autónomo en España

- **Tipo de número:** «Documento Nacional de Identidad», con el NIF. IVA, vacío si no aplica.
- **Documento:** certificado de situación censal de la Agencia Tributaria, en PDF tal como se descarga.
  Sede electrónica → Certificados → Censales → «Situación censal» → Solicitud (con Cl@ve o certificado). Sale al momento.
- **Dirección:** la del domicilio fiscal que aparece en el certificado, con el mismo código postal. Con otra
  dirección, o con una errata en el código postal, el rechazo es «We were not able to find all the required
  information on the document».
- El nombre comercial no sale en el certificado; vale el nombre legal completo.
- Respaldo si piden más: «Informe de actividades de trabajo autónomo» de la Seguridad Social (Importass → Vida
  laboral e informes). No sirve solo: no lleva la dirección fiscal.

Para una sociedad, el equivalente es el mismo certificado censal a nombre de la sociedad, con su NIF y su domicilio
social (sin comprobar todavía).

## A tener en cuenta

- Una ficha publicada no se puede borrar.
- Reclamar la ficha no garantiza salir mejor en las respuestas.
- El alta no se bloquea por este paso: se puede aplazar (`hseo aterrizaje omitir <web> 11`) y sale en el parte de los
  lunes hasta que se haga.
