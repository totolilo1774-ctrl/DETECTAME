# Aviso de privacidad de Detectame

> **Borrador de plantilla.** Este texto no es definitivo ni es asesoramiento legal. Antes de vender Detectame tiene que revisarlo un abogado, y hay que rellenar todos los datos marcados con «[RELLENAR]». Cuando esté revisado, quita este aviso.

Versión de este aviso: [RELLENAR: fecha de la versión revisada]

## En pocas palabras

- Detectame funciona en tu ordenador. **No envía nada al vendedor**: ni tus textos, ni tus libros, ni tus claves, ni datos de uso.
- Solo salen textos del ordenador cuando tú lo pides: en el **análisis completo** y en las **propuestas de reescritura** van a Anthropic, y en el análisis completo también a Pangram si has puesto su clave.
- Todo lo demás se queda en tu carpeta de datos, y puedes borrarlo cuando quieras.

## 1. Quién es el responsable

- Nombre o razón social: [RELLENAR: nombre y apellidos o razón social]
- NIF: [RELLENAR: NIF]
- Dirección: [RELLENAR: dirección postal completa]
- Correo de contacto: [RELLENAR: correo de contacto]

El vendedor solo trata los datos de tu compra y los mensajes de soporte que le envíes (apartado 6). No trata tus textos: nunca le llegan.

## 2. Lo que se guarda en tu ordenador

Detectame guarda sus datos en la carpeta **%APPDATA%\Detectame** (por ejemplo, C:\Users\tu-usuario\AppData\Roaming\Detectame):

- **referencia.sqlite:** la base de referencia, con las cifras de los libros que has añadido.
- **biblioteca:** una copia de cada libro o texto que has metido en la base, incluidos los textos de IA que pegues.
- **modelo.joblib** y **modelo.json:** tu detector propio, si lo has entrenado, y sus resultados de medición.
- **config.env:** tus claves de Anthropic y de Pangram. Se guardan **sin cifrar**, así que cualquiera que use tu sesión de Windows podría leerlas.
- **detectame.log:** un registro de errores para poder averiguar qué ha fallado. Guarda mensajes técnicos, no tus textos.
- **sesion.json:** una contraseña interna que solo vale mientras el programa está abierto.

Además, la ventana del programa (WebView2, de Microsoft) guarda sus datos en **%APPDATA%\pywebview**: la pestaña que tenías abierta, los colores, el tamaño de la letra y su caché.

Los textos que analizas no se guardan en el disco: solo están en la memoria mientras el programa está abierto. Si exportas un PDF, se guarda donde tú elijas.

## 3. Lo que se envía a Anthropic, y cuándo

Solo cuando pulsas **Analizar** con el nivel **Completo** o cuando pides **Propuestas de reescritura**. El análisis rápido no envía nada.

- **Análisis completo:** el texto que analizas, por bloques, junto con las cifras que ha calculado el programa y, si lo hay, el resultado de Pangram.
- **Propuestas de reescritura:** el fragmento elegido, los párrafos de antes y de después, sus cifras, un resumen de tu estilo y hasta tres pasajes cortos de los libros de la capa «Tus libros» de tu base, para que las propuestas suenen a ti.

El envío va directamente de tu ordenador a Anthropic, con tu clave. Anthropic está en Estados Unidos. Según sus condiciones y su centro de privacidad (noviembre de 2026):

- borra lo enviado a su API en un máximo de 30 días, salvo que lo marque por posible incumplimiento de su política de uso (hasta 2 años) o que la ley le obligue a guardarlo;
- no entrena sus modelos con lo enviado a la API, salvo que tú lo autorices.

Política de privacidad de Anthropic: https://www.anthropic.com/legal/privacy
Conservación de datos de la API: https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data

## 4. Lo que se envía a Pangram, y cuándo

Solo si has puesto una clave de Pangram y pulsas **Analizar** con el nivel **Completo**. Se envía el texto que analizas.

Pangram Labs está en Estados Unidos. Según su política de privacidad (agosto de 2025), no entrena con lo enviado y lo guarda hasta 30 días después de que cierres tu cuenta. Su política se apoya en tu consentimiento para llevar los datos a Estados Unidos y no menciona cláusulas contractuales tipo.

Política de privacidad de Pangram: https://www.pangram.com/privacy-policy

Pangram es opcional. Si no quieres enviarle nada, no pongas su clave o quítala en Configuración.

## 5. Si analizas textos de otras personas

Eres tú quien decide enviarlos a Anthropic o a Pangram. Asegúrate de que tienes derecho a hacerlo y no envíes textos con datos personales delicados (salud, ideas políticas, vida sexual, datos de menores…).

Si usas el modo Juez para valorar el texto de otra persona, ten en cuenta que el resultado es información sobre esa persona. No tomes ninguna decisión importante sobre ella basándote solo en el informe: una persona debe revisarlo, y quien ha escrito el texto tiene derecho a saber que se ha usado esta herramienta.

## 6. Los datos que trata el vendedor

- **Compra:** nombre, correo, país y datos del pago. Los recoge la plataforma de pago, [RELLENAR: nombre de la plataforma, por ejemplo Paddle], que actúa como vendedora y tiene su propio aviso de privacidad. El vendedor recibe lo necesario para darte la licencia y el soporte. Base legal: el contrato. Se guardan mientras dure la licencia y, después, el tiempo que exigen las normas fiscales (entre 4 y 6 años).
- **Soporte:** lo que escribas al correo de contacto. Base legal: el contrato y tu petición. Se guarda mientras haga falta para atenderte. No envíes tus textos ni tus claves por correo salvo que tú quieras.

El vendedor no vende tus datos ni los usa para publicidad.

## 7. Cómo borrarlo todo

1. **Las claves:** en Configuración, pulsa «Quitar» junto a cada clave.
2. **El programa:** Configuración de Windows → Aplicaciones → Detectame → Desinstalar.
3. **Tus datos:** el desinstalador **no** borra tu carpeta de datos, para que no pierdas tu base por error. Para borrarla, cierra Detectame, pulsa la tecla Windows + R, escribe **%APPDATA%** y borra las carpetas **Detectame** y **pywebview**. Esto elimina la base, la biblioteca, el detector, las claves y el registro de errores, y no se puede deshacer.
4. **Lo que tengan Anthropic o Pangram:** se rige por sus políticas. Puedes pedirles el borrado o cerrar tu cuenta con ellos.
5. **Lo que tenga el vendedor:** escribe a [RELLENAR: correo de contacto].

## 8. Tus derechos

Puedes pedir al vendedor acceso, rectificación, supresión, oposición, limitación y portabilidad de tus datos escribiendo a [RELLENAR: correo de contacto]. Si crees que no se han respetado tus derechos, puedes reclamar ante la Agencia Española de Protección de Datos (www.aepd.es).
