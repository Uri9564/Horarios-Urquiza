# Horarios Urquiza 3.0 — instalación desde cero

No necesitás haber instalado la versión 2 ni modificar tu página actual de Netlify. Esta carpeta contiene la web y el actualizador. Dejá Netlify activo hasta que pruebes el nuevo enlace. Elegí **una** de las dos opciones de hosting. GitHub Pages es la más simple y no requiere tarjeta, tokens ni Node.js.

## 1. Preparar el proyecto (para ambas opciones)

1. En la PC, descargá y descomprimí Horarios-Urquiza-3.zip. Dentro están `public`, `scripts`, `.github`, `vercel.json` y este instructivo. No subas el ZIP cerrado.
2. Creá una cuenta en https://github.com/signup si no tenés una. Instalá GitHub Desktop desde https://desktop.github.com/ (Windows o Mac) e iniciá sesión.
3. En GitHub Desktop elegí File > Add local repository y seleccioná la carpeta descomprimida, la que contiene `public`. Si te dice que todavía no es un repositorio, elegí crear uno en esa misma carpeta (no una subcarpeta). Alternativamente: File > New repository, nombre `horarios-urquiza`, y copiá todos los archivos descomprimidos en la carpeta del repositorio recién creado, incluidos `.github` y los archivos ocultos. No agregues una segunda carpeta intermedia. En Changes, hacé un commit con el texto `Version inicial` si hay archivos pendientes.
4. Presioná Publish repository. Nombre: `horarios-urquiza`. Para GitHub Pages gratuito, desmarcá Keep this code private (repositorio público). Para Vercel podés dejarlo privado. Confirmá que la rama principal se llame `main`. En github.com, abrí el repositorio y verificá que existan `public/index.html`, `scripts/update.py` y `.github/workflows/horarios.yml`.

## 2A. GitHub Pages (recomendado, más fácil)

1. En el repositorio, Settings > Pages. En Build and deployment > Source, elegí **GitHub Actions**. No es necesario seleccionar un workflow de ejemplo: ya está incluido.
2. Pasá al punto 3 (activar el actualizador). El mismo workflow publica la web por primera vez y también los cambios futuros.
3. Al finalizar correctamente, en Settings > Pages o en el job `pages` vas a ver la URL: `https://TU-USUARIO.github.io/horarios-urquiza/`. Abrila en el celular. No hay pantalla de bienvenida del hosting en la configuración normal de GitHub Pages.

## 2B. Vercel (alternativa, no hace falta hacer 2A)

Esta opción usa GitHub Actions para desplegar directamente con la CLI. Así no depende de si Vercel acepta automáticamente los commits del bot. Para una web personal no comercial, podés usar Hobby, sujeto a sus condiciones y límites.

1. Creá una cuenta en https://vercel.com/signup. Instalá Node.js LTS desde https://nodejs.org/.
2. En Windows, abrí Símbolo del sistema (CMD) dentro de la carpeta descomprimida: en el Explorador escribí `cmd` en la barra de dirección y presioná Enter. En Mac usá Terminal y entrá a la carpeta del proyecto. Ejecutá `npx --yes vercel@latest login` y luego `npx --yes vercel@latest link`. Iniciá sesión y elegí tu cuenta personal. Si todavía no existe el proyecto, crealo con nombre `horarios-urquiza` y directorio actual `./`. No uses otra carpeta ni un framework. Si pregunta si querés conectar Git, podés omitirlo: el workflow hará los despliegues. El archivo `vercel.json` ya configura `public` como salida estática.
3. La CLI crea `.vercel/project.json`. Abrilo con el Bloc de notas o editor de texto. Ahí están `orgId` y `projectId`. No publiques esa carpeta; está en `.gitignore`.
4. En https://vercel.com/account/tokens generá un token con acceso a la cuenta del proyecto. Elegí un vencimiento apropiado y guardalo de forma segura. En GitHub: repositorio > Settings > Secrets and variables > Actions > Secrets > New repository secret. Creá estos tres secretos (uno por uno):
   - `VERCEL_TOKEN`: el token generado.
   - `VERCEL_ORG_ID`: el `orgId` del JSON.
   - `VERCEL_PROJECT_ID`: el `projectId` del JSON.
   Nunca pegues el token en el código, en un chat ni en un archivo público.
5. En esa misma sección de GitHub, pestaña Variables > New repository variable, creá `HOST` con valor `vercel` (minúsculas). Esto desactiva los pasos de Pages y usa Vercel. **No** habilites GitHub Pages si elegiste Vercel.
6. Pasá al punto 3. Después de un despliegue correcto, Vercel mostrará tu dominio `*.vercel.app` en el panel del proyecto (Domains). Usá el dominio de producción, no una URL temporal de preview. Si aparece un inicio de sesión de Vercel, revisá Deployment Protection y que estés entrando al dominio público de producción. Al vencer el token, renovalo en GitHub.

## 3. Activar y verificar la actualización automática

1. En el repositorio de GitHub, abrí Settings > Actions > General y verificá que Actions esté habilitado. El workflow pide permiso `contents: write` para guardar cambios, más los permisos de publicación Pages. Si la política de tu cuenta impide escribir, revisá Workflow permissions y las reglas de la rama main. No hace falta crear tokens para GitHub Pages.
2. Entrá a Actions > **Actualizar y publicar Urquiza**. Si aparece un aviso para habilitar el workflow, aceptalo. Presioná Run workflow > Branch: main > Run workflow. (Si el primer push falló antes de configurar el hosting, es normal; esta ejecución lo vuelve a intentar.)
3. Abrí la ejecución y revisá los jobs. `preparar` descarga y valida el PDF; `pages` publica si elegiste GitHub Pages. En Vercel, el paso de publicación está dentro de `preparar`. Si la primera verificación falla pero el despliegue funciona, la web conserva los horarios originales; revisá el error antes de considerar activa la actualización automática.
4. Probá el nuevo enlace: elegí José M. Bosch > Martín Coronado, tocá Ahora y verificá que aparezcan las salidas directamente, sin pedir una hora ni tocar Consultar. Probá Otra hora y Todo el día. Verificá el texto de la fuente oficial y la vigencia inicial (14/12/2026).
5. El cron intenta revisar la fuente todos los días a las 07:23 de Argentina (10:23 UTC). No requiere que la PC o el celular estén encendidos. GitHub puede demorar tareas programadas. Si el repositorio es público y pasan 60 días sin actividad, GitHub puede desactivar el cron: revisá Actions periódicamente y volvé a habilitarlo si corresponde. Un repositorio privado de Vercel consume la cuota de Actions del plan; GitHub Pages gratuito requiere repositorio público.

## Qué hace y qué no hace

- Busca el PDF de horarios en la página oficial de Metrovías y comprueba su hash. Si cambia, valida estructura, estaciones, fechas, horas y excepciones; no aplica un cronograma con vigencia futura antes de su fecha.
- Si los datos pasan los controles, actualiza la web, guarda los cambios en GitHub y publica. Si el PDF cambia de formato, si no se encuentra un único PDF o si hay un fallo, conserva los últimos datos válidos y muestra una advertencia. Puede necesitar ajustar el importador para un cronograma futuro; no es una garantía de actualización con cualquier PDF.
- Si no hay cambios, no realiza despliegues diarios innecesarios. Si un despliegue falla después de guardar los cambios, ejecutá Run workflow manualmente para republicar. El indicador web no es un contador en vivo de verificaciones.
- La web no usa librerías externas, ni fuentes remotas, ni pantalla de bienvenida propia. Los horarios están incluidos en el HTML. La velocidad también depende de la red y del proveedor. Una app instalada como PWA puede mostrar brevemente la pantalla de arranque del sistema operativo.
- Conserva historial local, modo oscuro, instalación como app y caché offline tras una primera visita exitosa. En Chrome Android: menú > Añadir a pantalla de inicio / Instalar aplicación. Al cambiar de dominio, el historial de Netlify no se transfiere; instalá el nuevo enlace y luego eliminá el acceso anterior.
- No muestra demoras en vivo. Los feriados se eligen manualmente. Los horarios actuales se cargaron desde el PDF del 14/12/2026.

## Referencias oficiales

- GitHub Pages: https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site
- GitHub Desktop: https://docs.github.com/en/desktop/adding-and-cloning-repositories/adding-an-existing-project-to-github-using-github-desktop
- Vercel Actions: https://vercel.com/kb/guide/how-can-i-use-github-actions-with-vercel
- Vercel CLI: https://vercel.com/docs/cli/link
- Fuente de horarios: https://metrovias.com.ar/index.php/horarios-del-servicio-linea-urquiza/
