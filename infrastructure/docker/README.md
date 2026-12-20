# Docker explained: images, containers, volumes and networking

Video: Docker Explained: Images, Containers, Volumes and Networking, on [Systems with Ski](https://www.youtube.com/@SystemsWithSki).

The video uses a burger kitchen packed into a box. This folder and `../app` are the real thing behind it: a small Python web app, its Dockerfile, and a Compose file that adds PostgreSQL. You do not need to run any of it to follow the video.

## The idea in one paragraph

Code depends on the machine around it: the operating system, the language version, the libraries, the settings. A container packs the program together with those things so it behaves the same wherever it starts, on any machine with a compatible processor and kernel. An image is the packed box. A container is a running copy of it.

## The mapping the video uses

| In the story | In Docker |
|---|---|
| The recipe | Your code |
| The kitchen around it | The operating system, runtime, libraries, settings |
| The packed, sealed box | Image |
| A box that is open and cooking | Container |
| The packing list | Dockerfile |
| A tray in the box | Layer |
| A prep kitchen whose tools stay behind | Multi-stage build |
| The serving hatch | Port mapping |
| The cash tin kept outside the box | Volume |
| The intercom between boxes | Network |
| The order sheet for several boxes | Compose file |
| The depot | Registry |
| The label on the box | Tag |

## Run it

From the folder above this one:

```
bash demo/preflight.sh
bash demo/run-docker.sh
```

About six minutes the first time. It runs twelve small experiments (d01 to d12), prints what each one shows, and checks its own claims. Everything it creates is labelled, published on 127.0.0.1 only, and removed by `bash demo/cleanup.sh`. The main README explains the safety rules.

Or by hand:

```
docker build -t burgers:1.0.0 ../app
docker run --rm -p 127.0.0.1:18081:8000 burgers:1.0.0
curl http://127.0.0.1:18081/
docker compose -f compose.yaml up        # the app plus PostgreSQL (uses the image name sws-burger:1.0.0)
```

## What to look for

- **d03:** stop and start keeps what the container wrote. Remove loses it. A volume keeps it.
- **d05:** containers on a network you created find each other by name. A container off that network cannot.
- **d07:** change one line of code and the dependency layer is reused. Change the dependency list and it is rebuilt.
- **d10:** a key written into an image is readable in `docker image history`. A secret mount keeps it out of the layers, unless the build step itself copies or prints it.
- **d11:** three image sizes. For this app multi-stage barely beats a slim base, because nothing is compiled.

Numbers from one laptop are in [../RESULTS.md](../RESULTS.md).

## Things that are easy to get wrong

- A container is not a small virtual machine. Containers on one machine share a kernel. On a Mac that kernel belongs to a small Linux VM that Docker Desktop runs.
- "Nobody can reach a container without publishing a port" is only true from outside. Publishing (`-p`) opens a port on the host. Containers on the same Docker network can reach each other without it.
- The video says the build stage of a multi-stage build is "thrown away". More exactly: nothing from it is in the final image unless you copy it across. Its layers can stay in your local build cache, which is what makes the next build fast.
- Not every Dockerfile line makes a layer. `USER`, `CMD`, `ENV` and `EXPOSE` only change the image's settings.
- `latest` is an ordinary tag. It points at whatever it was last attached to.
- Name lookup between containers works on networks you create, not on Docker's default bridge network.
- Running as a non-root user limits damage. It does not make a container safe by itself.
- An environment variable keeps a secret out of the image, but anyone who can inspect the container can read it.
- Kubernetes does not need Docker. It runs images, and images follow an open standard (OCI).

## Check yourself

1. What is the difference between an image and a container?
2. Why does a container start faster than a virtual machine?
3. You removed a container and your data is gone. Why, and what should have held it?
4. When would you use a bind mount and not a volume?
5. Two containers cannot reach each other by name. What is the first thing to check?
6. Why does the order of lines in a Dockerfile change how long a rebuild takes?
7. What does a multi-stage build leave behind, and when is that worth it?
8. What can change under you if you deploy by tag? What cannot change if you deploy by digest?

## Interview questions

- Explain how containers isolate processes without each having its own kernel. What follows for security?
- Walk through what happens, layer by layer, when you rebuild an image after changing one source file.
- A teammate put an API key in an `ENV` line and deleted it in a later line. Is the key gone? What would you do now?
- Your image is 1.2 GB. How would you find out why, and what would you try first?
- Compose works well on your laptop. What does it not give you in production, and what does?
- How would you pass a database password to a container, and what are the weaknesses of each option?

## Exercises

1. Move `COPY server.py` above the dependency install in `../app/Dockerfile`, change one line of code, and time the rebuild.
2. Add a third service to `compose.yaml` (Redis, say) and make the app wait for it.
3. Add a dependency that has to be compiled, then compare the single-stage and multi-stage image sizes again.
4. Pull an image by digest instead of by tag. Then move the tag and pull both ways again.
5. Run the app with `--read-only` and find out what breaks, and what the smallest fix is.
6. Run it with a memory limit (`--memory 64m`) and find out what happens when it goes over.
