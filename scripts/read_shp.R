# %%
pacman::p_load(Ipaper, data.table, dplyr, lubridate, sf, sf2)

# %%
f = "C:/Users/hydro/Desktop/调研/data/shp/十堰_UrbanBasins.shp"
shp = read_sf(f)
x = subset(shp, NAME %in% c("孤山"))
st_range(shp, 1)
st_range(x, 0.1)
