# FAQ Plataforma PontIA CloudLab

## Acceso al campus

El acceso al campus se realiza con el correo de matricula. Si el estudiante no recuerda la contrasena, debe usar la opcion de recuperacion de contrasena y revisar la carpeta de spam. Si el correo de recuperacion no llega en 10 minutos, se recomienda abrir un ticket de tipo acceso.

## Error Docker no encontrado

Si aparece el mensaje `docker: command not found`, primero comprueba que Docker Desktop o Docker Engine esta instalado. En Linux, ejecuta `docker --version` y `sudo systemctl status docker`. Si Docker existe pero el usuario no tiene permisos, anade el usuario al grupo docker con `sudo usermod -aG docker $USER` y reinicia la sesion. En Windows con WSL, activa la integracion WSL desde Docker Desktop.

## Kubernetes no conecta

Si `kubectl get pods` devuelve un error de conexion, revisa que el contexto activo sea el del laboratorio con `kubectl config current-context`. Despues comprueba la VPN o el tunel del laboratorio y vuelve a descargar el kubeconfig desde el campus si ha caducado.

## Entrega de practicas

Las practicas se entregan en formato ZIP o repositorio Git, segun indique cada modulo. Antes de entregar, elimina claves API, tokens, ficheros `.env` y credenciales personales.
